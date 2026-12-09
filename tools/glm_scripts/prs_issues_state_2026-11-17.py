"""Свежие статусы НАШИХ PR и issues в апстримах - через GitHub API, только чтение.

    python prs_issues_state_2026-11-17.py --selftest
    python prs_issues_state_2026-11-17.py                 # прогон + снимок + дельта
    python prs_issues_state_2026-11-17.py --since 2026-11-16T00:00:00Z

Что меряет:
  1) находит ВСЕ наши открытые/закрытые/слитые PR и issues по автору (не по памяти о номерах) -
     `/pulls?state=all` и `/issues?state=all&creator=`; номера из памяти досылаются списком WATCH,
     чтобы не потерять чужую ветку обсуждения;
  2) по каждой позиции - state, merged_at, mergeable_state, ревью-вердикты, комментарии (сколько
     новых против прошлого снимка и кто последний), статус CI по head-коммиту;
  3) слитые PR сверяет с ЛОКАЛЬНЫМ деревом апстрима (`merge-base --is-ancestor`): слово «merged»
     из API без кода в нашем ref ничего не значит, и наоборот;
  4) дельта пишется относительно снимка `SNAPSHOT`: повторный прогон печатает, ЧТО именно изменилось,
     а не пересказывает состояние.

Коды возврата: 0 - мера состоялась; 2 - мера не состоялась (нет токена, сеть, 401/403/404) - это НЕ
«изменений нет». Токен берётся `git credential fill` и никогда не печатается; весь вывод проходит
санитайзер (`gh[pousr]_...`, `github_pat_...`), потому что чужие комментарии могут содержать ссылки
с токеном.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
SESS = HERE.parent / "2026-11-17_session"
SNAPSHOT = SESS / "prs_issues_state_2026-11-17.json"

# репа -> (каталог, предпочтительный remote апстрима, fallback-remote)
REPOS = {
    "Strata": (pathlib.Path(r"C:\Projects\Strata-3060Ti\engine"), "upstream", "origin"),
    "llama": (pathlib.Path(r"C:\Projects\Strata-3060Ti\llama.cpp"), "origin", "upstream"),
}
ME = "bahooo22"

# номера, которые ведём руками: PR - наши патчи, issue - наши постановки (в памяти вечера 16.11)
WATCH = {
    "Strata": {
        "pull": [5044, 5466, 5467, 5468, 5595],
        "issue": [5391, 5464, 5465],
    },
    "llama": {
        "pull": [31850],
        "issue": [29941, 30449],
    },
}

TOKEN_RE = re.compile(r"(gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,}|x-access-token)")

# Поиск ЧУЖИХ issue по моей конфигурации. Конфигурация снята 17.11 01:25 меркой
# `pc_config_2026-11-17.ps1` (см. память reference-pc-configuration), а не по памяти о ней:
#   ГПУ RTX 3060 Ti 8192 МиБ (sm_86), драйвер 621.14, CUDA 13.3 (nvcc V13.3.33);
#   ЦПУ i7-4790K 4/8 @ 4.0 ГГц (Haswell): AVX2 и FMA есть, AVX-512 НЕТ;
#   ОЗУ 31,9 ГиБ, 4 x 8 ГиБ DDR3-1600 в ДВУХ каналах (потолок ~25 ГБ/с), pagefile 16 ГиБ вручную;
#   ОС Windows 11 Pro 22631 x64; модели MoE в квантах UD-IQ4_XS / UD-IQ3_S / heretic Q4_K_M /
#   KAT Q5_K_S; окна 64k-160k; ноги Страта и llama.cpp; MTP; flash-attention на промпте;
#   offload и expert-cache; pinned host buffer.
# Группы - композитные (OR), чтобы уложиться в лимит /search (30 запросов в минуту): 5 на репу.
CONFIG_GROUPS = {
    "Strata": [
        ("железо ГПУ и память", '"3060 Ti" OR "8 GB" OR "8 GiB" OR OOM OR VRAM'),
        ("MoE и MTP", "MoE OR expert OR MTP"),
        ("prefill и attention", "prefill OR chunk OR attention"),
        ("длинные окна", "128k OR 160k OR context"),
        ("кванты", "Q4_K OR IQ4_XS OR IQ3 OR Q5_K"),
    ],
    "llama": [
        ("железо ГПУ и память", '"3060" OR sm_86 OR "8 GB" OR VRAM OR OOM'),
        ("процессор и наборы инструкций", "AVX2 OR AVX512 OR Haswell"),
        ("MoE и MMQ", "MoE OR expert OR mmq"),
        ("offload и стримы", 'offload OR pinned OR "upload stream"'),
        ("длинные окна и кванты", "128k OR 160k OR q4_k OR iq4_xs"),
    ],
}


def scrub(text: str) -> str:
    """Одна строка, не более 200 символов, без токеновидных подстрок."""
    one = re.sub(r"\s+", " ", (text or "").strip())
    one = TOKEN_RE.sub("<ТОКЕН>", one)
    return one[:200]


def git(repo: pathlib.Path, *args: str) -> tuple[int, str, str]:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def token_get() -> tuple[str | None, str]:
    """Токен из credential-хелпера; причину отказа возвращает строкой, сам токен не печатается."""
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={"PATH": "", "GIT_ASKPASS": "", "HOME": str(pathlib.Path.home()),
                            "USERPROFILE": str(pathlib.Path.home())})
    if p.returncode != 0:
        return None, f"git credential fill rc={p.returncode}: {scrub(p.stderr)[:120]}"
    secret = ""
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            secret = line[len("password="):].strip()
    return (secret, "") if secret else (None, "git credential fill вернул пустой password")


def api(tok: str, path: str) -> tuple[object | None, str]:
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={"Authorization": f"token {tok}", "User-Agent": ME,
                 "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return json.loads(r.read().decode("utf-8", "replace") or "null"), ""
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code} {e.reason} на {path}"
    except Exception as e:  # сеть/таймаут/не-JSON - мера не состоялась, а не «пусто»
        return None, f"сбой запроса {path}: {type(e).__name__}: {scrub(str(e))[:120]}"


def upstream_ref(repo: pathlib.Path, *names: str) -> tuple[str, str]:
    for n in names:
        rc, out, _ = git(repo, "remote", "get-url", n)
        if rc == 0 and out:
            m = re.search(r"github\.com[:/]+([^/]+)/(.+?)(?:\.git)?$", out)
            if m:
                return f"{m.group(1)}/{m.group(2)}", n
    return "", ""


def in_local_upstream(repo: pathlib.Path, sha: str, ref_name: str) -> str:
    """Слит ли коммит мержа в НАШЕ локальное дерево апстрима (только чтение).

    Найдённый объект ещё не значит «в апстриме нет»: в shallow-дереве merge-base и --grep
    молчат обо всём, что старше границы обрезки. Поэтому «НЕТ» печатается только при полной
    истории, а при обрезанной — явный вердикт «мера не состоялась».
    """
    if not sha:
        return "нет merge_commit_sha"
    if git(repo, "cat-file", "-e", sha + "^{commit}")[0]:
        return f"{sha[:9]} ещё не в локальном дереве (нужен fetch)"
    rc, _, _ = git(repo, "merge-base", "--is-ancestor", sha, ref_name)
    if rc == 0:
        return f"{sha[:9]} ЕСТЬ в {ref_name}"
    shallow = git(repo, "rev-parse", "--is-shallow-repository")[1].strip() == "true"
    if shallow:
        seen = len([x for x in git(repo, "log", "--oneline", ref_name)[1].splitlines() if x.strip()])
        return (f"{sha[:9]} НЕ находится в {ref_name}, но история обрезана "
                f"(shallow, видно {seen} коммитов) — это НЕ доказательство")
    return f"{sha[:9]} НЕТ в {ref_name}"


def item_state(tok: str, repo_key: str, num: int, kind: str, prev: dict) -> tuple[dict, list[str]]:
    """Один снимок + список строк дельты против prev (пустой prev = первый прогон)."""
    o = prev.get("obj") or {}
    d: list[str] = []
    detail, err = api(tok, f"/repos/{repo_key}/issues/{num}")
    if err:
        return {"error": err}, [f"    !! мера не состоялась: {err}"]
    is_pr = "pull_request" in detail
    st = {
        "num": num, "kind": "pull" if is_pr else "issue",
        "title": scrub(detail.get("title", "")),
        "state": detail.get("state"),
        "updated": detail.get("updated_at"),
        "comments": detail.get("comments", 0),
        "author": (detail.get("user") or {}).get("login"),
        "url": detail.get("html_url", ""),
    }
    if is_pr:
        pr, err2 = api(tok, f"/repos/{repo_key}/pulls/{num}")
        if err2:
            st["pr_error"] = err2
        elif pr:
            st.update({
                "merged": bool(pr.get("merged")),
                "merged_at": pr.get("merged_at"),
                "mergeable_state": pr.get("mergeable_state"),
                "draft": bool(pr.get("draft")),
                "head_sha": ((pr.get("head") or {}).get("sha") or "")[:40],
                "head_ref": (pr.get("head") or {}).get("ref"),
                "base_ref": (pr.get("base") or {}).get("ref"),
                "merge_sha": pr.get("merge_commit_sha"),
                "changed": pr.get("changed_files"),
                "additions": pr.get("additions"),
                "deletions": pr.get("deletions"),
            })
    # ревью - только у PR и только если они вообще были
    if is_pr:
        revs, _ = api(tok, f"/repos/{repo_key}/pulls/{num}/reviews?per_page=100")
        if isinstance(revs, list) and revs:
            st["reviews"] = [
                {"who": (r.get("user") or {}).get("login"), "state": r.get("state"),
                 "at": r.get("submitted_at")} for r in revs[-3:]]
        heads, _ = api(tok, f"/repos/{repo_key}/pulls/{num}/requested-reviewers")
        if isinstance(heads, dict) and heads.get("reviewers"):
            st["requested"] = [x.get("login") for x in heads["reviewers"]][:8]
    # комментарии: последние три + сколько новых против снимка
    com, err3 = api(tok, f"/repos/{repo_key}/issues/{num}/comments?per_page=100&sort=created&direction=desc")
    if isinstance(com, list):
        st["last_comments"] = [
            {"who": (c.get("user") or {}).get("login"), "at": c.get("created_at"),
             "id": c.get("id"), "body": scrub(c.get("body", ""))} for c in com[:3]]
        known = set(prev.get("comment_ids") or [])
        if known:
            new = [c for c in com if c.get("id") not in known]
            st["new_comments"] = len(new)
            if new:
                d.append(f"    новых комментариев с прошлого снимка: {len(new)}")
                for c in new[:4]:
                    d.append(f"      {(c.get('user') or {}).get('login')} "
                             f"{(c.get('created_at') or '')[:16]} :: {scrub(c.get('body', ''))[:150]}")
    elif err3:
        d.append(f"    !! комментарии не сняты: {err3}")
    # CI по head-коммиту
    if is_pr and st.get("head_sha"):
        runs, _ = api(tok, f"/repos/{repo_key}/commits/{st['head_sha']}/check-runs?per_page=50")
        if isinstance(runs, dict):
            agg: dict[str, int] = {}
            for r in runs.get("check_runs", []):
                key = str(r.get("status")) + (":" + str(r.get("conclusion")) if r.get("status") == "completed" else "")
                agg[key] = agg.get(key, 0) + 1
            st["checks"] = agg
    # дельта по полям
    if o:
        for k in ("state", "merged", "merged_at", "mergeable_state", "head_sha", "updated"):
            if k in st and st.get(k) != o.get(k):
                d.append(f"    изменено {k}: {o.get(k)!r} -> {st.get(k)!r}")
    return st, d


def config_scan(tok: str, repo_key: str, label: str, since: str, detail_budget: int) -> tuple[int, list[dict]]:
    """Чужие issue, относящиеся к моей конфигурации: пять композитных запросов на репу.

    Без фильтра по дате, чтобы видеть и старые открытые проблемы; сортировка по updated desc,
    поэтому «свежие» (движение с `since`) идут отдельным списком с последним комментарием,
    а остальные печатаются строкой - покрытие виднее, чем выдача из памяти.
    """
    fails = 0
    hits: dict[int, dict] = {}
    for name, terms in CONFIG_GROUPS[label]:
        q = f"repo:{repo_key} is:issue {terms}"
        url = "/search/issues?" + urllib.parse.urlencode(
            {"q": q, "sort": "updated", "order": "desc", "per_page": 30})
        data, err = api(tok, url)
        if err or not isinstance(data, dict):
            emit(f"  !! {label} / {name}: {err or 'нечитаемый ответ'} - группа НЕ покрыта")
            fails += 1
            continue
        rows = data.get("items") or []
        emit(f"  {label} / {name}: найдено всего {data.get('total_count')}, снято последних {len(rows)}")
        for it in rows:
            h = hits.setdefault(it["number"], {
                "num": it["number"], "title": scrub(it.get("title", "")), "state": it.get("state"),
                "updated": it.get("updated_at") or "", "comments": it.get("comments", 0),
                "author": (it.get("user") or {}).get("login"), "url": it.get("html_url", ""),
                "labels": [l.get("name") for l in (it.get("labels") or []) if l.get("name")][:6],
                "groups": []})
            if name not in h["groups"]:
                h["groups"].append(name)
    moved = sorted([h for h in hits.values() if h["updated"] >= since],
                   key=lambda x: x["updated"], reverse=True)
    old = sorted([h for h in hits.values() if h["updated"] < since], key=lambda x: x["updated"], reverse=True)
    emit(f"  уникальных issue по всем группам {len(hits)}, с движением с {since[:10]}: {len(moved)}")
    for h in moved:
        emit(f"\n    #{h['num']} [{h['state']}] изменён {h['updated'][:16]}  комментариев {h['comments']}"
             f"  от {h['author']}  :: {', '.join(h['groups'])}")
        emit(f"      {h['title']}")
        if h["labels"]:
            emit(f"      метки: {', '.join(h['labels'])}")
        if detail_budget > 0:
            detail_budget -= 1
            com, err = api(tok, f"/repos/{repo_key}/issues/{h['num']}/comments"
                                "?per_page=3&sort=created&direction=desc")
            if isinstance(com, list) and com:
                c = com[0]
                emit(f"      последний комментарий {(c.get('created_at') or '')[:16]} "
                     f"{(c.get('user') or {}).get('login')}: {scrub(c.get('body', ''))[:170]}")
            elif err:
                emit(f"      !! комментарий не снят: {err}")
    if old:
        emit(f"\n    без движения с {since[:10]} (для полноты картины, {len(old)} шт., топ-15):")
        for h in old[:15]:
            emit(f"      #{h['num']} [{h['state']}] {h['updated'][:10]} {h['title'][:110]}")
    return fails, list(hits.values())


def emit(text: str = "") -> None:
    print(text, flush=True)


def one_repo(tok: str, repo_key: str, label: str, since: str, prev_all: dict) -> tuple[list[dict], int]:
    """Наши PR и issue в одной репе: список по автору + досланные номера из WATCH."""
    fails = 0
    found: dict[int, str] = {}
    for path, why in ((f"/pulls?state=all&per_page=100&sort=updated&direction=desc", "pull"),
                      (f"/issues?state=all&creator={ME}&per_page=100&sort=updated&direction=desc", "issue")):
        data, err = api(tok, f"/repos/{repo_key}{path}")
        if err:
            emit(f"  !! {label}: {why}-список не снят - {err}")
            fails += 1
            continue
        for row in data or []:
            if (row.get("user") or {}).get("login") != ME:
                continue
            if why == "pull" and "pull_request" not in row:
                continue
            if why == "issue" and "pull_request" in row:
                continue
            found[row["number"]] = why
        emit(f"  {label}: {why}-список апстрима отдан {len(data or [])} строк, наших {sum(1 for n, w in found.items() if w == why)}")
    for n in WATCH.get(label, {}).get("pull", []) + WATCH.get(label, {}).get("issue", []):
        found.setdefault(n, "watch")
    snap: list[dict] = []
    for num in sorted(found):
        prev = prev_all.get(f"{label}#{num}") or {}
        st, delta = item_state(tok, repo_key, num, found[num], prev)
        tag = {"pull": "PR", "issue": "issue", "watch": "?"}[found[num]]
        merged = "MERGED" if st.get("merged") else st.get("state", "?").upper()
        moved = "  << ДВИЖЕНИЕ" if (st.get("updated") or "") >= since else ""
        emit(f"\n--- {label} {tag} #{num} [{merged}]  CI={st.get('mergeable_state', '-')}"
             f"  изменён {(st.get('updated') or '')[:16]}{moved}")
        emit(f"    {st.get('title', '')}")
        if st.get("head_ref"):
            emit(f"    {st.get('head_ref')} -> {st.get('base_ref')}  файлов {st.get('changed')}"
                 f"  +{st.get('additions')}/-{st.get('deletions')}")
        if st.get("reviews"):
            for r in st["reviews"]:
                emit(f"    ревью: {r['who']} {r['state']} {(r['at'] or '')[:16]}")
        if st.get("requested"):
            emit("    ждут ревью от: " + ", ".join(x for x in st["requested"] if x))
        if st.get("checks"):
            emit("    проверки: " + ", ".join(f"{k} {v}" for k, v in sorted(st["checks"].items())))
        for c in st.get("last_comments", []):
            emit(f"    коммент {c['at'][:16]} {c['who']}: {c['body'][:130]}")
        if st.get("new_comments"):
            emit(f"    !! НОВЫХ комментариев с прошлого снимка: {st['new_comments']}")
        if delta:
            for x in delta:
                emit("  " + x)
        if st.get("merged"):
            repo_dir = REPOS[label][0]
            ref = "refs/remotes/upstream/main" if label == "Strata" else "refs/remotes/origin/master"
            emit("    мерж-коммит: " + in_local_upstream(repo_dir, st.get("merge_sha") or "", ref))
        if st.get("error"):
            fails += 1
        snap.append({k: v for k, v in st.items() if k != "error"})
    return snap, fails


def selftest() -> int:
    """Саботаж: подсаженный токен обязан исчезнуть, а чистый вход - остаться байт-в-байт."""
    bad = "см. https://x/a?token=ghp_" + "A" * 24 + " и github_pat_" + "b" * 20
    out = scrub(bad)
    if "ghp_" in out or "github_pat_" in out or "x-access-token" in scrub("x-access-token"):
        emit("selftest FAIL: санитайзер пропустил токен")
        return 1
    clean = "обычная строка без секретов"
    if scrub(clean) != clean:
        emit("selftest FAIL: санитайзер испортил чистый вход")
        return 1
    if scrub("a" * 500) != "a" * 200:
        emit("selftest FAIL: обрезка не работает")
        return 1
    emit(f"selftest OK: саботаж (длина {len(bad)}) зачищен -> длина {len(out)}, чистый вход не тронут")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--ours", action="store_true", help="наши PR и issues по автору")
    ap.add_argument("--config", action="store_true", help="чужие issue по моей конфигурации")
    ap.add_argument("--since", default="2026-11-16T00:00:00Z")
    args = ap.parse_args()
    if not (args.ours or args.config):
        args.ours = args.config = True
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.selftest:
        return selftest()

    SESS.mkdir(parents=True, exist_ok=True)
    prev_all: dict = {}
    if SNAPSHOT.exists():
        try:
            prev_all = json.loads(SNAPSHOT.read_text(encoding="utf-8")).get("items", {})
            emit(f"снимок для дельты: {SNAPSHOT.name} записей {len(prev_all)}")
        except Exception as e:
            emit(f"!! прежний снимок не читается ({type(e).__name__}) - дельта не состоится")
    else:
        emit("прежнего снимка нет - это базовый прогон, дельта со следующего раза")

    tok, err = token_get()
    if not tok:
        emit(f"МЕРА НЕ СОСТОЯЛАСЬ: {err}")
        return 2

    new_items: dict = {}
    cfg_items: dict = {}
    fails = 0
    for label, (path, up_a, up_b) in REPOS.items():
        if not path.exists():
            emit(f"\n=== {label}: каталог {path} не найден - нога пропущена")
            fails += 1
            continue
        repo_key, used = upstream_ref(path, up_a, up_b)
        # «our tip» раньше снимался с HEAD, а в дереве llama HEAD сидит на bench-3060ti -
        # это не тот кончик, который мы пушим. Берём первую существующую ветку синка и
        # заодно печатью глубины истории защищаемся от ложных «НЕТ» ниже по выводу.
        head = git(path, "rev-parse", "--abbrev-ref", "HEAD")[1]
        our_ref = our_tip = ""
        for cand in ("refs/remotes/fork/master", "refs/remotes/origin/main",
                     "refs/remotes/origin/master", "refs/heads/master", "refs/heads/main"):
            if git(path, "rev-parse", "--verify", "-q", cand)[0] == 0:
                our_ref, our_tip = cand, git(path, "rev-parse", "--short", cand)[1]
                break
        shal = " | история ОБРЕЗАНА (shallow)" if \
            git(path, "rev-parse", "--is-shallow-repository")[1].strip() == "true" else ""
        emit(f"\n=== {label}: апстрим {repo_key} (remote {used}) | наш кончик {our_tip} {our_ref} | "
             f"HEAD {head}{shal}")
        if not repo_key:
            emit(f"  !! {label}: github-remote не распознан - мера не состоялась")
            fails += 1
            continue
        if args.ours:
            emit(f"\n--- {label}: наши PR и issues (автор {ME})")
            snap, f2 = one_repo(tok, repo_key, label, args.since, prev_all)
            fails += f2
            for st in snap:
                key = f"{label}#{st['num']}"
                new_items[key] = {
                    "obj": st,
                    "comment_ids": [c["id"] for c in st.get("last_comments", []) if c.get("id")],
                }
        if args.config:
            emit(f"\n--- {label}: issue по моей конфигурации "
                 f"({', '.join(n for n, _ in CONFIG_GROUPS[label])})")
            f3, cfg_hits = config_scan(tok, repo_key, label, args.since, 12)
            fails += f3
            cfg_items[label] = cfg_hits
    if args.config:
        (SESS / "prs_issues_config_2026-11-17.json").write_text(
            json.dumps({"taken_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                        "since": args.since, "items": cfg_items}, ensure_ascii=False, indent=1),
            encoding="utf-8")
    SNAPSHOT.write_text(json.dumps({"taken_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                                    "items": new_items}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    emit(f"\nснимок записан: {SNAPSHOT} (записей {len(new_items)})")
    emit(f"итог: {'ВСЕ МЕРЫ СОСТОЯЛИСЬ' if not fails else f'ПУНКТОВ С ОТКАЗОМ МЕРЫ {fails}'} "
         f"(rc={0 if not fails else 2}: при rc=2 вывод не читается как «изменений нет»)")
    return 0 if not fails else 2


if __name__ == "__main__":
    raise SystemExit(main())
