"""Область действия CI по факту нашего дифа + гигиена строк (CRLF / финальный newline).

    python ci_diff_scope.py [--selftest]

Для каждого из четырёх PR:
  1) файлы base..head локальным git, без сети;
  2) по каждому файлу мерка: есть ли CR в блобе, кончается ли переводом строки, есть ли
     хвостовые пробелы - ровно те три правила, которые заявлены в [*] у .editorconfig;
  3) какие workflow'и репозитория заводит этот набор файлов по своим paths-фильтрам,
     а какие не заведут (и почему).

Пути GitHub filters - подмножество glob: ** = любой путь, * = не через /, ? = один символ
не /. Реализовано в to_regex(); его и проверяет selftest вместе с меркой строк.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile

try:
    import yaml
except ImportError:
    yaml = None

ROOT = "E:/eXample/Documents/Source/Github/Strata-3060Ti"
PRS = [
    ("llama.cpp #31850", ROOT + "/llama-master", "origin/master",
     "70d6f1b06e24efd7d7e679b3896005283943052b"),
    ("Strata #5466", ROOT + "/engine", "origin/main", "e74ccf1e70fabd8ec7e7858c792fe066936d1422"),
    ("Strata #5467", ROOT + "/engine", "origin/main", "04d13e7aa660ef6af3e28ddd6ddb334211632495"),
    ("Strata #5468", ROOT + "/engine", "origin/main", "f4324e03e5b45672c83629ecbcf3decc738b1caa"),
]


def sh(cwd: str, *args: str) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True).stdout


def changed_files(cwd: str, base: str, head: str) -> list:
    """[(файл, +строк, -строк)] по merge-base, как это считает GitHub для PR."""
    mb = sh(cwd, "git", "merge-base", base, head).strip()
    out = sh(cwd, "git", "diff", "--numstat", "--no-renames", mb, head)
    res = []
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        a, b, path = parts
        res.append((path, a, b))
    return res


def line_hygiene(cwd: str, head: str, path: str) -> tuple:
    """(CR_в_блобе, есть_финальный_перевод_строки, число_строк_с_хвостовыми_пробелами)."""
    try:
        blob = subprocess.run(["git", "show", "%s:%s" % (head, path)],
                              cwd=cwd, capture_output=True, check=True).stdout
    except subprocess.CalledProcessError:
        return (None, None, None)          # файл удалён в head
    if blob == b"":
        return (False, True, 0)            # пустой файл: переводов строк нет, претензий нет
    cr = b"\r" in blob
    final_nl = blob.endswith(b"\n")
    tail_ws = sum(1 for ln in blob.split(b"\n")
                  if ln.rstrip(b"\r") != ln.rstrip(b"\r").rstrip(b" \t"))
    return (cr, final_nl, tail_ws)


def to_regex(pat: str) -> re.Pattern:
    """GitHub paths-glob -> regex (** любой путь, * не через /, ? один символ не /)."""
    out, i = [], 0
    while i < len(pat):
        c = pat[i]
        if pat.startswith("**/", i):
            out.append("(?:[^/]*/)*"); i += 3
        elif pat.startswith("/**", i):
            out.append("/.*"); i += 3
        elif c == "**":
            out.append(".*"); i += 2
        elif c == "*":
            out.append("[^/]*"); i += 1
        elif c == "?":
            out.append("[^/]"); i += 1
        elif c == "[":
            j = pat.find("]", i)
            if j < 0:
                out.append(re.escape(c)); i += 1
            else:
                cls = pat[i + 1:j].replace("/", "")
                neg = cls.startswith("!")
                out.append("[^]" if neg else "[")
                if not neg:
                    out.append(re.escape(cls).replace("\\-", "-"))
                out.append("]")
                i = j + 1
        else:
            out.append(re.escape(c)); i += 1
    return re.compile("^" + "".join(out) + "$")


def paths_fire(patterns: list, files: list) -> list:
    """файлы, которые попадают хотя бы под один paths-паттерн (пусто = фильтр не задан -> все)."""
    if not patterns:
        return list(files)
    rx = [to_regex(p) for p in patterns]
    return [f for f in files if any(r.match(f) for r in rx)]


PR_EVENTS = ("pull_request", "pull_request_target")
# события, которые даёт обычный push в ветку PR (без этого фильтра мерка завышает число запусков)
FIRING_TYPES = ("opened", "synchronize", "reopened")


def trig_config(on):
    """[(событие, конфиг)] для pull_request* или [] , если таких триггеров нет.
    on: списком ([push, pull_request]) и пустой блок `pull_request:` (= без фильтров)
    здесь же, иначе мерка молча потеряет workflow."""
    if isinstance(on, list):
        return [(e, {}) for e in PR_EVENTS if e in on]
    if isinstance(on, str):
        return [(on, {})] if on in PR_EVENTS else []
    if not isinstance(on, dict):
        return []
    return [(e, on[e] if isinstance(on[e], dict) else {})
            for e in PR_EVENTS if e in on]


def fires(cfg) -> bool:
    """Заведётся ли workflow на push в ветку PR по его types."""
    types = cfg.get("types")
    return not types or any(t in FIRING_TYPES for t in (types if isinstance(types, list) else [types]))


def workflow_filters(wf_dir: str):
    """([(файл, имя, событие, cfg)], [(файл, имя, события)]) по каталогу workflow.
    Второй список - те, у кого вообще нет pull_request*: их диф не проверяет ни при каких paths,
    без этой корзины число заведённых не сходится с инвентарём каталога."""
    res, no_pr = [], []
    for fn in sorted(os.listdir(wf_dir)):
        if not fn.endswith((".yml", ".yaml")):
            continue
        with open(os.path.join(wf_dir, fn), encoding="utf-8") as fh:
            doc = yaml.safe_load(fh)
        on = doc.get("on") if "on" in doc else doc.get(True)   # ловушка: on -> True
        cfgs = trig_config(on)
        if not cfgs:
            events = (on if isinstance(on, list) else list(on) if isinstance(on, dict)
                      else [on] if isinstance(on, str) else [])
            no_pr.append((fn, doc.get("name", fn), events))
        for ev, cfg in cfgs:
            res.append((fn, doc.get("name", fn), ev, cfg))
    return res, no_pr


def report(label: str, cwd: str, base: str, head: str) -> None:
    print("=" * 78)
    print("%s  %s  head=%s" % (label, cwd, head[:10]))
    files = changed_files(cwd, base, head)
    print("файлов в дифе: %d" % len(files))
    for path, a, b in files:
        cr, fnl, tws = line_hygiene(cwd, head, path)
        if cr is None:
            print("  %-52s +%s/-%s  (удалён)" % (path, a, b))
            continue
        bad = []
        if cr:
            bad.append("CR в блобе")
        if fnl is False:
            bad.append("нет финального перевода строки")
        if tws:
            bad.append("хвостовые пробелы: %d стр." % tws)
        print("  %-52s +%s/-%s  %s" % (path, a, b, "; ".join(bad) or "чисто"))
    wf_dir = os.path.join(cwd, ".github", "workflows")
    if not os.path.isdir(wf_dir) or yaml is None:
        print("  (фильтры не разобраны: нет каталога или PyYAML)")
        return
    names = [f for f, _, _ in files]
    fire, by_paths, by_types = [], [], []
    with_pr, no_pr = workflow_filters(wf_dir)
    for fn, name, ev, cfg in with_pr:
        pats = cfg.get("paths") or []
        hit = paths_fire(pats, names)
        if not hit:
            by_paths.append((name, fn, pats, ev))
        elif not fires(cfg):
            by_types.append((name, fn, cfg.get("types"), ev))
        else:
            fire.append((name, fn, len(hit), bool(pats), ev))
    print("заводятся (%d):" % len(fire))
    for name, fn, n, filtered, ev in sorted(fire):
        print("  %-34s %-32s %d/%d файлов%s%s" % (
            name, fn, n, len(files),
            "" if filtered else " (фильтр не задан)",
            "" if ev == "pull_request" else " [" + ev + "]"))
    print("НЕ заводятся по paths (%d):" % len(by_paths))
    for name, fn, pats, ev in sorted(by_paths):
        print("  %-34s %-32s paths: %s" % (name, fn, "; ".join(pats)[:110]))
    if by_types:
        print("НЕ заводятся по types (%d):" % len(by_types))
        for name, fn, types, ev in sorted(by_types):
            print("  %-34s %-32s types: %s" % (name, fn, types))
    if no_pr:
        print("ВООВЩЕ без pull_request-триггера (%d):" % len(no_pr))
        for fn, name, events in sorted(no_pr, key=lambda x: x[1]):
            print("  %-34s %-32s события: %s" % (name, fn, ",".join(str(e) for e in events)[:90]))
    # сверка с каталогом: мерка обязана объяснять все файлы, иначе часть CI просто не попала в отчёт
    total = len([f for f in os.listdir(wf_dir) if f.endswith((".yml", ".yaml"))])
    with_files = {fn for fn, _, _, _ in with_pr}
    without_files = {fn for fn, _, _ in no_pr}
    print("сверка каталога: файлов %d, с pull_request* %d, без %s, сумма %d%s" % (
        total, len(with_files), len(without_files), len(with_files) + len(without_files),
        "" if len(with_files) + len(without_files) == total else "  -> РАСХОЖДЕНИЕ %d" % (
            total - len(with_files) - len(without_files))))


def selftest() -> int:
    fails = 0
    # 1. glob-семантика GitHub: * не пересекает /, ** пересекает
    cases = [
        ("**/*.cu", "ggml/src/ggml-cuda/foo.cu", True),
        ("**/*.cu", "ggml/src/ggml-cuda/sub/deep/bar.cu", True),
        ("**/*.cu", "ggml/src/ggml-cuda/foo.cpp", False),
        ("ggml/src/*", "ggml/src/ggml-cuda.cu", True),
        ("ggml/src/*", "ggml/src/ggml-cuda/foo.cu", False),   # * не через /
        ("ggml/src/ggml-cuda/**", "ggml/src/ggml-cuda/x/y.cuh", True),
        ("src/llama-graph*", "src/llama-graph.cpp", True),
        ("bench/prompts/**", "bench/prompts/a/b.txt", True),
    ]
    for pat, path, want in cases:
        got = bool(to_regex(pat).match(path))
        if got != want:
            print("  FAIL    glob %r на %r: получил %s, ждал %s" % (pat, path, got, want))
            fails += 1
    # 2. мерка строк обязана различать три дефекта и чистый файл
    def blob_case(name, data, want):
        """Байты фикстуры должны дойти до блоба без нормализации: хостовой core.autocrlf=true
        иначе переписывает CRLF в LF на git add, и кейс про CR молча самопроверяется."""
        with tempfile.TemporaryDirectory() as d:
            def g(*a):
                return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf"] + list(a),
                                      cwd=d, capture_output=True, text=True, check=True)
            g("init", "-q", ".")
            with open(os.path.join(d, "f.c"), "wb") as fh:
                fh.write(data)
            g("add", "f.c")
            # проверка живости фикстуры: байты в блобе равны поданным (text=True нельзя -
            # universal newlines сам съедает CRLF и кейс станет ложноположительным)
            in_blob = subprocess.run(["git", "-c", "core.autocrlf=false", "show", ":f.c"],
                                     cwd=d, capture_output=True, check=True).stdout
            if in_blob != data:
                print("  FAIL    фикстура %s: блоб %r != вход %r (нормализация съела байты)"
                      % (name, in_blob, data))
                return 1
            g("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x")
            sha = g("rev-parse", "HEAD").stdout.strip()
            got = line_hygiene(d, sha, "f.c")
            ok = got == want
            print("  %-7s %s%s" % ("OK" if ok else "FAIL", name,
                                   "" if ok else " -> %r, ждал %r" % (got, want)))
            return 0 if ok else 1
    fails += blob_case("CR + финальный LF", b"a\r\nb\r\n", (True, True, 0))
    fails += blob_case("CR + нет финального LF", b"a\r\nb", (True, False, 0))
    fails += blob_case("чистый", b"a\nb\n", (False, True, 0))
    fails += blob_case("нет финального LF", b"a\nb", (False, False, 0))
    fails += blob_case("хвостовые пробелы", b"a  \nb\n", (False, True, 1))
    # 3. пустой paths-фильтр = «идёт на любой PR», непустой обязан отсеивать
    if paths_fire([], ["x/y.c"]) != ["x/y.c"]:
        print("  FAIL    пустой paths-фильтр должен пропускать все файлы")
        fails += 1
    if paths_fire(["**/*.py"], ["a.c", "b.py"]) != ["b.py"]:
        print("  FAIL    paths-фильтр не отсеял чужой файл")
        fails += 1
    # 4. разбор on: - формы, на которых мерка раньше молча теряла workflow
    for on, want, why in [
        (["push", "pull_request"], [("pull_request", {})], "on: списком"),
        ({"pull_request": None}, [("pull_request", {})], "пустой pull_request: = без фильтров"),
        ({"push": {"branches": ["master"]}}, [], "нет pull_request -> пропустить"),
        ({"pull_request": {"paths": ["**/*.cu"]}},
         [("pull_request", {"paths": ["**/*.cu"]})], "полный блок"),
        ({"pull_request_target": {"types": ["labeled"]}},
         [("pull_request_target", {"types": ["labeled"]})], "pull_request_target тоже считаем"),
    ]:
        got = trig_config(on)
        ok = got == want
        print("  %-7s %s%s" % ("OK" if ok else "FAIL", why, "" if ok else " -> %r" % (got,)))
        if not ok:
            fails += 1
    # 5. types: push в ветку PR даёт opened/synchronize/reopened, labeled - нет
    for cfg, want, why in [
        ({}, True, "types не задан -> любое событие PR"),
        ({"types": ["opened", "synchronize", "reopened"]}, True, "штатные types"),
        ({"types": ["labeled"]}, False, "только labeled -> на наш push не заведётся"),
        ({"types": "closed"}, False, "одиночный тип строкой"),
    ]:
        got = fires(cfg)
        ok = got == want
        print("  %-7s %s%s" % ("OK" if ok else "FAIL", why, "" if ok else " -> %r" % (got,)))
        if not ok:
            fails += 1
    # 6. workflow без pull_request* обязан попасть во вторую корзину, а не исчезнуть из отчёта
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "pr.yml"), "w", encoding="utf-8") as fh:
            fh.write("name: Have PR\non:\n  pull_request:\n    paths: ['**/*.cu']\n")
        with open(os.path.join(d, "pushonly.yml"), "w", encoding="utf-8") as fh:
            fh.write("name: Push Only\non:\n  push:\n    branches: [master]\n")
        with open(os.path.join(d, "listform.yml"), "w", encoding="utf-8") as fh:
            fh.write("name: List Form\non: [push, pull_request]\n")
        got_with, got_without = workflow_filters(d)
        want_with = {"Have PR", "List Form"}
        want_without = {"Push Only"}
        seen_with = {name for _, name, _, _ in got_with}
        seen_without = {name for _, name, _ in got_without}
        if seen_with != want_with or seen_without != want_without:
            print("  FAIL    корзина по триггерам: заведено %r, без PR %r"
                  % (sorted(seen_with), sorted(seen_without)))
            fails += 1
        else:
            print("  OK      без pull_request* -> в отдельную корзину, не потерян")
    print("selftest: %d отказов" % fails)
    return 1 if fails else 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    for label, cwd, base, head in PRS:
        report(label, cwd, base, head)
    return 0


if __name__ == "__main__":
    sys.exit(main())
