# -*- coding: utf-8 -*-
"""[5] Инвентарь CI: какие workflow реально срабатывают на PR #31850 и #5466-#5468.

Read-only локальный разбор YAML в .github/workflows llama-master и Strata engine: pull_request-триггеры
(branches/paths/types), имена jobs, названия артефактов, наличие ctest/editorconfig/fatal-warnings.
Никакой сети, никаких git-записей, дерево не меняется.

Ловушка, которую мерка учитывает: PyYAML разбирает ключ `on:` как булев True, поэтому читают и "on", и True.
"""
import os
import re
import subprocess
import sys

import yaml

REPOS = {
    "llama.cpp (мастер)": "E:/eXample/Documents/Source/Github/Strata-3060Ti/llama-master/.github/workflows",
    "Strata (engine)": "E:/eXample/Documents/Source/Github/Strata-3060Ti/engine/.github/workflows",
}


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def on_of(doc):
    for key in ("on", True):
        if isinstance(doc, dict) and key in doc:
            return doc[key]
    return None


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def pr_block(on):
    if not isinstance(on, dict):
        return None
    for key in ("pull_request", "pull_request_target"):
        if key in on:
            return {key: on[key]}
    return None


def artifacts_of(text):
    out = []
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if "upload-artifact" in ln or "download-artifact" in ln:
            for j in range(i, min(i + 7, len(lines))):
                m = re.match(r"^\s+(name|path):\s*(.+?)\s*$", lines[j])
                if m:
                    out.append("%s=%s" % (m.group(1), m.group(2)))
                    break
    return out


def jobs_of(doc):
    jobs = doc.get("jobs") if isinstance(doc, dict) else None
    if not isinstance(jobs, dict):
        return []
    res = []
    for jname, jbody in jobs.items():
        needs = []
        if isinstance(jbody, dict):
            needs = as_list(jbody.get("needs"))
            cond = jbody.get("if")
            if cond:
                needs.append("if: " + str(cond)[:60])
        res.append("%s%s" % (jname, (" <- " + ", ".join(str(n) for n in needs)) if needs else ""))
    return res


def selftest():
    """Контроль живости мерки: она обязана различать PR-триггер, его отсутствие и булев ключ `on`."""
    llama = REPOS["llama.cpp (мастер)"]
    cases = [("build-cuda-ubuntu.yml", True), ("build-cuda-windows.yml", False), ("editorconfig.yml", True),
             ("build-cpu.yml", True)]
    bad = 0
    for fn, want in cases:
        doc = yaml.safe_load(read(os.path.join(llama, fn)))
        got = pr_block(on_of(doc)) is not None
        print("  selftest %-26s PR=%s ожидалось %s -> %s" % (fn, got, want, "ok" if got == want else "ОШИБКА"))
        bad += (got != want)
    # ключ `on:` в YAML 1.1 разбирается как True - без этого все файлы выглядели бы без триггеров
    doc = yaml.safe_load(read(os.path.join(llama, "editorconfig.yml")))
    print("  selftest ключ on распознан как: %r -> %s"
          % ("on" if "on" in doc else (True if True in doc else "НЕ НАЙДЕН"),
             "ok" if on_of(doc) is not None else "ОШИБКА"))
    bad += (on_of(doc) is None)
    # paths-фильтр CUDA job обязан включать ggml-cuda, иначе вывод «workflow не запустится» был бы ложным
    body = pr_block(on_of(yaml.safe_load(read(os.path.join(llama, "build-cuda-ubuntu.yml")))))["pull_request"]
    paths = as_list(body.get("paths"))
    print("  selftest paths CUDA-PR содержит ggml-cuda: %s -> %s"
          % (any("ggml-cuda" in p for p in paths), "ok" if any("ggml-cuda" in p for p in paths) else "ОШИБКА"))
    bad += (not any("ggml-cuda" in p for p in paths))
    print("  selftest: %d отказов" % bad)
    return 1 if bad else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    for label, wf_dir in REPOS.items():
        print("\n================== %s ==================" % label)
        if not os.path.isdir(wf_dir):
            print("  нет каталога %s" % wf_dir)
            continue
        for fn in sorted(os.listdir(wf_dir)):
            if not fn.endswith((".yml", ".yaml")):
                continue
            path = os.path.join(wf_dir, fn)
            text = read(path)
            try:
                doc = yaml.safe_load(text)
            except Exception as exc:
                print("  %-36s YAML ОШИБКА: %s" % (fn, str(exc)[:120]))
                continue
            if not isinstance(doc, dict):
                print("  %-36s пустой/не словарь" % fn)
                continue
            name = doc.get("name", fn)
            on = on_of(doc)
            trig = pr_block(on)
            others = [k for k in (on or {}).keys()] if isinstance(on, dict) else [str(on)]
            print("  %-36s name=%-30s триггеры=%s" % (fn, name, ", ".join(str(o) for o in others)))
            if not trig:
                print("      PR-ТРИГГЕРА НЕТ")
            for tkey, tbody in (trig or {}).items():
                if tbody is None or isinstance(tbody, str):
                    print("      %s: без фильтров (любой PR)" % tkey)
                    continue
                br = as_list(tbody.get("branches"))
                pi = as_list(tbody.get("paths-ignore"))
                pa = as_list(tbody.get("paths"))
                ty = as_list(tbody.get("types"))
                print("      %s: types=%s branches=%s" % (tkey, ",".join(map(str, ty)) or "-",
                                                           ",".join(map(str, br)) or "-"))
                if pa:
                    print("        paths      = %s" % "; ".join(map(str, pa))[:420])
                if pi:
                    print("        paths-ignore = %s" % "; ".join(map(str, pi))[:420])
                if not pa and not pi:
                    print("        paths: фильтр не задан - workflow идёт на любой PR")
            jb = jobs_of(doc)
            print("      jobs: %s" % (", ".join(jb) or "-"))
            arts = artifacts_of(text)
            if arts:
                print("      artifacts/steps: %s" % "; ".join(dict.fromkeys(arts))[:400])
            flags = []
            if re.search(r"LLAMA_FATAL_WARNINGS=ON|-Werror", text):
                flags.append("fatal-warnings")
            if "ctest" in text:
                flags.append("ctest")
            if "editorconfig" in text:
                flags.append("editorconfig")
            if "compute-sanitizer" in text:
                flags.append("compute-sanitizer")
            if flags:
                print("      гейты в теле: %s" % ", ".join(flags))

    print("\n== особые проверки ==")
    for f in ("E:/eXample/Documents/Source/Github/Strata-3060Ti/llama-master/.editorconfig",
              "E:/eXample/Documents/Source/Github/Strata-3060Ti/engine/.editorconfig"):
        print("  %-92s %s" % (f.replace("E:/eXample/Documents/Source/Github/Strata-3060Ti/", ""),
                              "есть" if os.path.exists(f) else "НЕТ"))
    for root in ("llama-master", "engine"):
        f = "E:/eXample/Documents/Source/Github/Strata-3060Ti/%s/.gitattributes" % root
        if os.path.exists(f):
            txt = read(f)
            hits = [ln for ln in txt.splitlines() if re.search(r"eol|text|autocrlf", ln)]
            print("  %s/.gitattributes: строк %d, строк про eol/text: %d" % (root, len(txt.splitlines()), len(hits)))
            for ln in hits[:8]:
                print("      %s" % ln)
        else:
            print("  %s/.gitattributes: НЕТ" % root)
    for root in ("llama-master", "engine", "engine-fa", "engine-b2"):
        d = "E:/eXample/Documents/Source/Github/Strata-3060Ti/%s" % root
        if not os.path.isdir(d):
            continue
        rc, out = run(["git", "-C", d, "config", "--get", "core.autocrlf"])
        rc2, head = run(["git", "-C", d, "rev-parse", "--abbrev-ref", "HEAD"])
        rc3, tip = run(["git", "-C", d, "rev-parse", "--short", "HEAD"])
        print("  %-12s branch=%-22s HEAD=%-10s core.autocrlf=%s (rc %d/%d/%d)"
              % (root, head.strip() or "?", tip.strip() or "?", out.strip() or "(не задан)", rc, rc2, rc3))
    return 0


def run(args):
    res = subprocess.run(args, capture_output=True)
    return res.returncode, res.stdout.decode("utf-8", "replace")


if __name__ == "__main__":
    sys.exit(main())
