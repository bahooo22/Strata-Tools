"""Инвентарь Actions + разовый workflow_dispatch релизного job комплекта.

    python kit418_actions.py            # только чтение: видимость реп, свежие runs
    python kit418_actions.py --dispatch # + POST kit-release.yml на ref из --ref, тег из --tag
    python kit418_actions.py --releases # релизы/теги форка: есть ли куда класть ассет
    python kit418_actions.py --workflows # yml в ветвях: унаследованные от апстрима удалены

Токен берётся из git credential fill и никогда не печатается.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPOS = ("bahooo22/Strata", "bahooo22/llama.cpp")
WORKFLOW = "kit-release.yml"
DEFAULT_REF = "kit-ci-live"
# Ветви, где обязаны лежать только наши yml: унаследованные от апстрима удалены с каждой.
WORKFLOW_REFS = {
    "bahooo22/Strata": ("main", "kit-ci-live"),
    "bahooo22/llama.cpp": ("master", "kit-all-sync"),
}


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в git credential fill")


TOK = token()


def req(method: str, path: str, body=None, accept="application/vnd.github+json"):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(API + path, data=data, method=method, headers={
        "Authorization": "token " + TOK,
        "Accept": accept,
        "User-Agent": "strata-kit-ci/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(r, timeout=90) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:400]


def releases(repo: str) -> int:
    """Есть ли в форке релиз, куда workflow кладёт ассет (gh release upload по тегу)."""
    st, rels = req("GET", "/repos/%s/releases?per_page=15" % repo)
    if st != 200:
        print("  релизы не удался st=%s %s" % (st, str(rels)[:160]))
    else:
        print("  релизов: %s" % len(rels))
        for r in rels:
            assets = ", ".join("%s(%d Б)" % (a["name"], a["size"]) for a in r.get("assets", []))
            print("   %-14s name=%-28s draft=%s prerelease=%s assets=[%s]" %
                  (r["tag_name"], (r.get("name") or "")[:28], r["draft"],
                   r["prerelease"], assets[:160]))
    st, tags = req("GET", "/repos/%s/tags?per_page=100" % repo)
    if st != 200:
        print("  теги не удался st=%s %s" % (st, str(tags)[:160]))
    else:
        print("  тегов (первые 100): %s" % ", ".join(t["name"] for t in tags[:100]))
    return 0


def wf_inventory(repo: str) -> int:
    """Файлы .github/workflows по ветвям + состояние включённых workflow: унаследованных быть не должно.

    Возвращает 0, если во всех перечисленных ветвях лежат только наши kit-*.yml; 1 - находка
    (чужой yml или выключенный workflow); 2 - проверка не состоялась (API недоступен, каталог
    не читается). «Пустой список» сам по себе не успех: он может значить, что ветку не отдали.
    """
    refs = WORKFLOW_REFS.get(repo, ())
    if not refs:
        print("  для этой репы нет списка ветвей в WORKFLOW_REFS - проверка не состоялась")
        return 2
    bad = 0
    st, body = req("GET", "/repos/%s/actions/workflows?per_page=100" % repo)
    if st != 200:
        print("  список workflow не удался st=%s %s" % (st, str(body)[:160]))
        return 2
    items = body.get("workflows", [])
    if not items:
        print("  список workflow пуст - мерка не имеет входа, это rc=2, а не «всё чисто»")
        return 2
    print("  workflow (API): %s" % body.get("total_count"))
    for w in items:
        state = w.get("state")
        name = w.get("name", "")
        path = w.get("path", "")
        if state != "active" or not path.split("/")[-1].startswith("kit-"):
            print("   НАХОДКА state=%-9s %-28s %s" % (state, name[:28], path))
            bad += 1
        else:
            print("   ok %-30s %s" % (name[:30], path))
    for ref in refs:
        st, body = req("GET", "/repos/%s/contents/.github/workflows?ref=%s" % (repo, ref))
        if st != 200:
            print("  %s: каталог workflows не отдан st=%s %s" % (ref, st, str(body)[:160]))
            return 2
        names = sorted(f["name"] for f in body if f.get("type") == "file")
        # Файл с суффиксом .disabled Actions не читает: движок берёт только .yml и .yaml.
        # Значит он инертен, и называть его находкой нельзя - иначе мера врёт на чистом форке.
        inert = [n for n in names if n.endswith(".disabled")]
        live = [n for n in names if not n.endswith(".disabled") and not n.startswith("kit-")]
        print("  %-14s файлов: %d - %s" % (ref, len(names), ", ".join(names)))
        if inert:
            print("   инертно (Actions их не читает): %s" % ", ".join(inert))
        if live:
            print("   НАХОДКА %s: унаследованные yml: %s" % (ref, ", ".join(live)))
            bad += len(live)
    if bad:
        print("  ИТОГО находок: %d" % bad)
        return 1
    print("  ИТОГО: только наши kit-*.yml, все active")
    return 0


def main() -> int:
    dispatch = "--dispatch" in sys.argv
    if "--releases" in sys.argv:
        for repo in REPOS:
            print("=== %s" % repo)
            releases(repo)
        return 0
    if "--workflows" in sys.argv:
        # Вход по умолчанию - наши форки и наши ветви. --repo/--ref позволяют снять ту же мерку
        # по чужому дереву (контроль находки: апстрим llama.cpp обязан дать десятки yml).
        if "--repo" in sys.argv:
            repo = sys.argv[sys.argv.index("--repo") + 1]
            refs = ([r.strip() for r in sys.argv[sys.argv.index("--ref") + 1].split(",")]
                    if "--ref" in sys.argv else ["HEAD"])
            WORKFLOW_REFS[repo] = tuple(refs)
            return wf_inventory(repo)
        rc = 0
        for repo in REPOS:
            print("=== %s" % repo)
            rc = max(rc, wf_inventory(repo))
        return rc
    ref = (sys.argv[sys.argv.index("--ref") + 1] if "--ref" in sys.argv else DEFAULT_REF)
    for repo in REPOS:
        st, meta = req("GET", "/repos/" + repo)
        if st != 200:
            print("=== %s: список реп не удался st=%s %s" % (repo, st, meta))
            continue
        print("=== %s private=%s fork=%s actions_visibility=%s" %
              (repo, meta.get("private"), meta.get("fork"), meta.get("visibility")))
        st, runs = req("GET", "/repos/%s/actions/runs?per_page=12" % repo)
        if st != 200:
            print("  runs не удался st=%s %s" % (st, runs))
            continue
        for r in runs.get("workflow_runs", [])[:12]:
            print("  run %-12s %-28s %-14s %-10s %-14s %s @ %s" %
                  (r["id"], r["name"][:28], r["event"], r["head_branch"][:14],
                   r["status"], r.get("conclusion"), r["created_at"]))
        st, usage = req("GET", "/repos/%s/actions/usage/billed-minutes" % repo)
        print("  billed-minutes st=%s %s" % (st, usage if st == 200 else str(usage)[:120]))
    if dispatch:
        tag = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else ""
        st, body = req("POST", "/repos/bahooo22/Strata/actions/workflows/%s/dispatches" % WORKFLOW,
                       {"ref": ref, "inputs": {"tag": tag}})
        print("dispatch st=%s ref=%s tag=%r body=%s" % (st, ref, tag, str(body)[:200]))
        return 0 if st == 204 else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
