import re
import sys
import urllib.request

UA = {"User-Agent": "qoder-agent/1.0"}


def fetch(url: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA)) as r:
        return r.read().decode("utf-8", "replace")


def clean(cell: str) -> str:
    cell = re.sub(r"<br\s*/?>", " ", cell, flags=re.I)
    cell = re.sub(r"<[^>]+>", "", cell)
    cell = (
        cell.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&#8599;", "")
    )
    return " ".join(cell.split())


def tables(md: str):
    for m in re.finditer(r"<table[^>]*>(.*?)</table>", md, flags=re.S | re.I):
        rows = []
        for tr in re.finditer(r"<tr[^>]*>(.*?)</tr>", m.group(1), flags=re.S | re.I):
            cells = re.findall(
                r"<t[hd][^>]*>(.*?)</t[hd]>", tr.group(1), flags=re.S | re.I
            )
            rows.append([clean(c) for c in cells])
        if rows:
            yield rows


def main() -> None:
    for repo in sys.argv[1:]:
        print(f"\n{'#' * 20} {repo} {'#' * 20}")
        try:
            md = fetch(f"https://huggingface.co/{repo}/raw/main/README.md")
        except Exception as exc:  # noqa: BLE001
            print(f"ERR {exc}")
            continue
        for i, rows in enumerate(tables(md)):
            print(f"\n----- table {i} ({len(rows)} rows) -----")
            for r in rows:
                line = " | ".join(x[:34] for x in r)
                print(line[:400])


if __name__ == "__main__":
    main()
