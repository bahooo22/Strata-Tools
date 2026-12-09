#!/usr/bin/env python3
r"""Применимость profiles-drafts-bat-fix.patch и его эффект на мерке расхождений.

Мерим на копии в E:\tmp\bats-verify: patch -p0 + повторный прогон llama_bat_vs_fast.py
на исправленную копию - вывод «расхождений стало N» снят меркой, а не обещан.

Хвостовой \r в строках дифа обязателен: батники в CRLF, и без него patch переписывает
затронутые строки в LF (см. exp_patch_crlf.py: тело=lf -> rc=0, но правки не байт-в-байт).
С \r внутри строк обычный mode patch видит разделитель CRLF и роняет все хунки
«different line endings» - рабочий вызов для этого дифа: patch -p0 --binary.
git apply тем временем берёт тот же файл без флагов, поэтому проверяем оба.

Запуск: python verify_bat_patch.py
"""
import pathlib
import re
import shutil
import subprocess
import sys

DRAFTS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
                      r"\2026-11-08_session\profiles-drafts")
PATCH = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
                     r"\2026-11-08_session\profiles-drafts-bat-fix.patch")
FIXED = pathlib.Path(r"E:\tmp\bats-fixed")
WORK = pathlib.Path(r"E:\tmp\bats-verify")
HERE = pathlib.Path(__file__).resolve().parent
PY = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe")


def rel_patch(text):
    return re.sub(r"^(---|\+\+\+) [^\t\n]*?profiles-drafts/([^\t\n]+)", r"\1 \2", text, flags=re.M)


def total(div_dir):
    """Итоговое число реальных расхождений по выводу меры на этом наборе батников."""
    r = subprocess.run([str(PY), "-X", "utf8", str(HERE / "llama_bat_vs_fast.py"),
                        "--dir", str(div_dir)], capture_output=True, text=True, encoding="utf-8")
    m = re.search(r"ИТОГО реальных расхождений по всем сравнениям: (\d+)", r.stdout)
    return m.group(1) if m else f"<мера молчит: rc={r.returncode} {r.stderr[:120]}>"


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)


def main():
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    names = sorted(p.name for p in DRAFTS.glob("run_llama_*.bat"))
    for n in names:
        shutil.copyfile(DRAFTS / n, WORK / n)
    rp = WORK / "bat-fix.rel.patch"
    # newline="" и на чтении, и на записи: диф в CRLF, любой перевод строк здесь ломает совпадение
    with open(PATCH, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    with open(rp, "w", encoding="utf-8", newline="") as fh:
        fh.write(rel_patch(raw))

    ver = run(["patch", "--version"], WORK).stdout.splitlines()[0]
    print(f"батников: {len(names)}   {ver}")

    for label, cmd in (("patch -p0 --binary", ["patch", "-p0", "--no-backup-if-mismatch",
                                               "--binary", "-i", rp.name]),
                       ("patch -p0 (без --binary)", ["patch", "-p0", "--no-backup-if-mismatch",
                                                     "-i", rp.name]),
                       ("git apply -p0", ["git", "apply", "--whitespace=nowarn", "-p0", rp.name])):
        for n in names:
            shutil.copyfile(DRAFTS / n, WORK / n)
        r = run(cmd, WORK)
        bad = [n for n in names if (WORK / n).read_bytes() != (FIXED / n).read_bytes()]
        tail = (r.stdout + r.stderr).strip().splitlines()
        print(f"\n{label}: rc={r.returncode}, байт-в-байт с исправленными копиями "
              f"{len(names) - len(bad)}/{len(names)}")
        if bad:
            print("  не совпали: " + ", ".join(bad))
        if r.returncode and tail:
            print("  " + " | ".join(x.strip() for x in tail[-2:]))
        if label.startswith("patch -p0 --binary"):
            pr = r

    # финальный набор - тот, что дал рабочий вызов, пересобираем его заново
    for n in names:
        shutil.copyfile(DRAFTS / n, WORK / n)
    run(["patch", "-p0", "--no-backup-if-mismatch", "--binary", "-i", rp.name], WORK)
    diff = [n for n in names if (WORK / n).read_bytes() != (FIXED / n).read_bytes()]
    print(f"\nпатч == исправленные копии (байт-в-байт, CRLF сохранён): "
          f"{len(names) - len(diff)}/{len(names)}")
    if diff:
        print("РАСХОЖДЕНИЕ в файлах: " + ", ".join(diff))

    crlf = {n: (WORK / n).read_bytes().count(b"\r") == (WORK / n).read_bytes().count(b"\n")
            for n in names}
    print(f"CRLF цел во всех файлах после патча: {all(crlf.values())} "
          f"(без \r остались: {', '.join(n for n, ok in crlf.items() if not ok) or 'нет'})")

    was, now = total(DRAFTS), total(WORK)
    print(f"\nэффект на мере расхождений: было {was} -> стало {now}")
    return 0 if not diff and pr.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
