# -*- coding: utf-8 -*-
"""Форма пяти гейт-веток на текущем каноне (пересъём D144 как перечитываемой меры).

Вопрос, из-за которого снята мера: в списке refs для пула у pr/4 и pr/5 sha ветки `feature/pr-N-verify`
совпадает с tip самой фичи, и служебного коммита с `ci-verify.yml` в них нет. Нужно отличить потерю
служебного коммита от дизайна (у этих слоёв `ci.yml` уже в дереве и принимает `feature/**` в `on.push`).

Мера читает tips и гейты из `hashes.txt` (носитель канона), а не держит sha в тексте: прошлые редакции
мер с зашитыми sha переживали складки молча и печатали «находок 0» на замещённом каноне.
"""
import re
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = "E:/eXample/Documents/Source/Github/Fork/xswitcher"
HASHES = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/hashes.txt"


def git(*a):
    p = subprocess.run(["git", "-C", REPO] + list(a), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip()


def canon():
    tips, gates = {}, {}
    for line in open(HASHES, encoding="utf-8"):
        m = re.match(r"^(pr/\d-[a-z0-9-]+)\s+tip\s+([0-9a-f]{7})\s+\(", line)
        if m:
            tips[m.group(1)] = m.group(2)
        m = re.match(r"^\s*head_sha гейта = ([0-9a-f]{7,40})", line)
        if m:
            gates[len(gates) + 1] = m.group(1)[:7]
    if len(tips) != 5 or len(gates) != 5:
        raise SystemExit("ПРЕКРАТИНО: из hashes.txt разобрано tips=%d gates=%d, а надо 5 и 5"
                         % (len(tips), len(gates)))
    return tips, gates


def main():
    tips, gates = canon()
    names = sorted(tips)
    findings = []
    print("=== канон из hashes.txt ===")
    for i, n in enumerate(names, 1):
        print("  %-20s tip %s, гейт %s" % (n, tips[n], gates[i]))

    print("=== что лежит в каждом срезе и что этим гейтится ===")
    for i, n in enumerate(names, 1):
        tip, gate = tips[n], gates[i]
        rc_live, _ = git("cat-file", "-e", "%s:.github/workflows/ci.yml" % tip)
        rc_verify, _ = git("cat-file", "-e", "%s:.github/workflows/ci-verify.yml" % gate)
        rc_gate_ci, _ = git("cat-file", "-e", "%s:.github/workflows/ci.yml" % gate)
        branches = ""
        if rc_gate_ci == 0:
            rc, out = git("show", "%s:.github/workflows/ci.yml" % gate)
            m = re.search(r"branches:\s*\[([^\]]*)\]", out)
            branches = m.group(1) if m else "?"
        same = "гейт == tip" if gate == tip else "гейт на %d комм. выше" % (
            int(git("rev-list", "--count", "%s..%s" % (tip, gate))[1] or 0))
        print("  %-8s tip: ci.yml %s | гейт: ci-verify.yml %s, ci.yml %s %s | %s"
              % (n.split("-")[0], "ЕСТЬ" if rc_live == 0 else "нет",
                 "ЕСТЬ" if rc_verify == 0 else "нет",
                 "ЕСТЬ" if rc_gate_ci == 0 else "нет",
                 ("on.push " + branches) if branches else "", same))
        # Контракт формы: если служебного ci-verify.yml в гейте нет, то обязан быть ci.yml, принимающий
        # ветку feature/** - иначе push гейта не запустит ни одну проверку.
        if rc_verify != 0:
            if rc_gate_ci != 0:
                findings.append("%s: в гейте %s нет ни ci-verify.yml, ни ci.yml - push не запустит проверки"
                                % (n, gate))
            elif "feature/**" not in branches:
                findings.append("%s: гейт %s опирается на ci.yml, но там в on.push нет feature/** (%s)"
                                % (n, gate, branches))
        # И наоборот: если ci-verify.yml есть, он обязан принимать feature/**.
        if rc_verify == 0:
            rc, out = git("show", "%s:.github/workflows/ci-verify.yml" % gate)
            m = re.search(r"branches:\s*\[([^\]]*)\]", out)
            got = m.group(1) if m else "?"
            if "feature/**" not in got:
                findings.append("%s: ci-verify.yml гейта %s не принимает feature/** (%s)"
                                % (n, gate, got))

    print("=== контрпроверка предиката (иначе вывод «гейт запустит проверки» ничего не стоит) ===")
    # Живой текст портить нельзя, поэтому проверяется сам предикат на двух синтетических блоках: узкий
    # обязан считаться непринятием, широкий - принятием.
    cases = [('on:\n  push:\n    branches: ["main"]', False),
             ('on:\n  push:\n    branches: ["main", "feature/**"]', True)]
    for text, want in cases:
        m = re.search(r"branches:\s*\[([^\]]*)\]", text)
        got = bool(m) and "feature/**" in m.group(1)
        print("  блок %-28s принятие feature/**: %s (ожидалось %s) - %s"
              % ("только main" if not want else "main + feature/**", got, want,
                 "совпало" if got == want else "ПАДАЮ: предикат лжёт"))
        if got != want:
            findings.append("предикат on.push различает не все случаи - форма гейтов не доказана")
    rc, out = git("show", "%s:.github/workflows/ci-verify.yml" % gates[1])
    m = re.search(r'branches:\s*\["main"\]', out)
    print("  ci-verify.yml гейта pr/1 содержит узкий блок branches:[\"main\"]: %s"
          % ("да (ПАДАЮ: гейт не примет feature/*)" if m else "нет, блок шире"))
    if m:
        findings.append("ci-verify.yml гейта pr/1 принимает только main - push verify-ветки не запустит job")

    if findings:
        for f in findings:
            print("НАХОДКА: %s" % f)
        print("итог: находок %d" % len(findings))
        return 1
    print("итог: находок 0 - пять гейт-веток запускают проверки, форма слоёв 1-3 и 4-5 различается "
          "по наличию ci.yml в самом срезе")
    return 0


if __name__ == "__main__":
    sys.exit(main())
