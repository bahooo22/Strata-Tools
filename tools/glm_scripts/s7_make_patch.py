#!/usr/bin/env python3
# Собирает PATCH.diff для переноса пакета тегов статей из копии H в канон docs.
# Формат - git extended diff: заголовок diff --git, mode, index c blob-hash, unified-тело.
# Пути в заголовке - a/docs/<name> и b/docs/<name>, чтобы патч применялся -p1 в корне канона.
import difflib
import hashlib
import os
import sys

CANON = "C:/Projects/Strata-3060Ti/docs/"
COPY = "C:/Projects/Strata-3060Ti/tmp/docs-article-tags/docs/"
OUT = "E:/tmp/PATCH-doc-article-tags.diff"
STAT = "E:/tmp/s7_patch_stat.txt"

# Переносимые файлы (список A + projects.js и test_projects.js, которых в списке нет).
FILES = [
    "tag-catalog.json",
    "article-tags.json",
    "article-tags.review.json",
    "tag_migrate.py",
    "build_manifest.py",
    "app.js",
    "projects.js",
    "style.css",
    "tests/test_tag_catalog.py",
    "tests/test_projects.js",
    "tag-migration-report.md",
    "tag-migration-report.json",
]
SKIP = ["data.js", "charts-data.js", "manifest.js"]


def blob_sha(data):
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


def main(argv):
    out = []
    rows = []
    crlf = []
    for name in FILES:
        a_path, b_path = CANON + name, COPY + name
        if not os.path.isfile(b_path):
            rows.append("%-30s НЕТ В КОПИИ" % name)
            continue
        b_data = open(b_path, "rb").read()
        a_data = open(a_path, "rb").read() if os.path.isfile(a_path) else None
        if b_data.count(b"\r\n") != (a_data or b"").count(b"\r\n"):
            crlf.append("%s: канон %d, копия %d CRLF" % (name, (a_data or b"").count(b"\r\n"),
                                                         b_data.count(b"\r\n")))
        if a_data == b_data:
            rows.append("%-30s SAME" % name)
            continue
        a_lines = (a_data or b"").decode("utf-8").splitlines(keepends=True)
        b_lines = b_data.decode("utf-8").splitlines(keepends=True)
        body = list(difflib.unified_diff(a_lines, b_lines,
                                        fromfile="a/docs/" + name if a_data is not None else "/dev/null",
                                        tofile="b/docs/" + name, lineterm="\n"))
        header = ["diff --git a/docs/%s b/docs/%s" % (name, name)]
        if a_data is None:
            header.append("new file mode 100644")
            header.append("index 0000000..%s" % blob_sha(b_data)[:7])
        else:
            header.append("index %s..%s 100644" % (blob_sha(a_data)[:7], blob_sha(b_data)[:7]))
        added = sum(1 for ln in body if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in body if ln.startswith("-") and not ln.startswith("---"))
        rows.append("%-30s %s +%d/-%d  blob %s..%s" % (
            name, "NEW" if a_data is None else "MOD", added, removed,
            (blob_sha(a_data)[:7] if a_data is not None else "0000000"), blob_sha(b_data)[:7]))
        # unified_diff с keepends даёт строки без перевода в конце последней строки хедера
        out.extend(header)
        for ln in body:
            out.append(ln.rstrip("\n"))
    text = "\n".join(out) + "\n"
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    total_a = sum(int(r.split("+")[1].split("/")[0]) for r in rows if "+" in r and "blob" in r)
    total_d = sum(int(r.split("/-")[1].split(" ")[0]) for r in rows if "/-" in r and "blob" in r)
    lines = []
    lines.append("файлов в списке: %d, пересобираемых A: %s" % (len(FILES), ", ".join(SKIP)))
    lines.extend(rows)
    lines.append("итог: +%d/-%d строк, байт %d" % (total_a, total_d, len(text.encode("utf-8"))))
    if crlf:
        lines.append("РАЗЛИЧИЯ CRLF (патч перетирает окончания):")
        lines.extend("  " + c for c in crlf)
    else:
        lines.append("CRLF: окончаний строк не менялось ни в одном файле")
    report = "\n".join(lines) + "\n"
    with open(STAT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(report)
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
