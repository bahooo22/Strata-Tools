"""Privacy-мерка по выходам H с рабочим non-vacuity контролем (версия 2).

Игла берётся ДОСЛОВНО из строки исходника: фрагмент без backslash-escape и без перевода
строки, длиной >= 60 знаков. Тогда он обязан.Find'иться в той же строке исходника
(контроль: мера не вакуумная) и одновременно является тем текстом, который попал бы в .md
при протечке тела сообщения.

Выход: для каждого лога - число дампов, число игл, попаданий в исходник (ожидание == иглам),
попаданий в выход H (ожидание 0).
"""

import io
import os
import re
import sys

LIVE = r"C:/Projects/Strata-3060Ti/tmp/log2md-live"
RUNS = r"C:/Users/eXample/.qoder/logs/runs"

RE_DUMP = re.compile(r"\[permission-check\][^\n]{0,200}?context=\{")
RE_TXT = re.compile(r'"(?:content|text)"\s*:\s*"([^"]{40,4000})"')


def collect(src, limit=40):
    """Игла = дословный префикс тела сообщения до первого backslash (>= 40 знаков).

    Такой фрагмент встречается в строке исходника побайтно, поэтому контроль
    «игла найдена в исходнике» обязан сработать, а протечка в .md была бы найдена так же.
    """
    needles = []
    dumps = 0
    with io.open(src, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not RE_DUMP.search(line):
                continue
            dumps += 1
            for m in RE_TXT.finditer(line):
                body = m.group(1)
                cut = body.split("\\", 1)[0]
                if len(cut) < 40:
                    continue
                frag = cut[:200]
                if frag not in line or frag in needles:
                    continue
                needles.append(frag)
                break
            if len(needles) >= limit:
                break
    return dumps, needles


def main():
    for fn in sorted(os.listdir(LIVE)):
        if not fn.endswith(".md"):
            continue
        name = fn[:-3]
        src = os.path.join(RUNS, name, "qodercli.log")
        dst = os.path.join(LIVE, fn)
        if not os.path.exists(src):
            print("%s: исходник не найден" % name[:34])
            continue
        dumps, ns = collect(src)
        out = io.open(dst, encoding="utf-8", errors="replace").read()
        in_src = 0
        with io.open(src, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                for n in ns:
                    if n in line:
                        in_src += 1
                if in_src >= len(ns):
                    break
        hit_out = sum(1 for n in ns if n in out)
        print("%-36s дампов=%d игл=%d в_исходнике=%d в_выходе_H=%d"
              % (name[:36], dumps, len(ns), in_src, hit_out), flush=True)
        if hit_out:
            for n in ns:
                if n in out:
                    print("   ПОТЕЧКА: %s" % n[:90])
                    break
    return 0


if __name__ == "__main__":
    sys.exit(main())
