"""Инвентарь релиза комплекта в форке Strata: ассеты по байтам + как перезапускается прогон.

Только чтение: GET /releases, GET на workflow-файлы. Никащих записей, удалений и пушей.
Токен (если приватное) берётся из git credential fill внутри скрипта и НЕ печатается.
Вердикт: 0 = снимок снят, 2 = снимок не состоялся (HTTP-ошибка или пустой вход).
"""
import json
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

OWNER = "bahooo22"
REPO = "Strata"
UA = {"User-Agent": "strata-kit-release-inventory/1.0", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read()
            return resp.status, body
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except Exception as exc:  # сеть/DNS
        print(f"[NOT MEASURED] {url}: {type(exc).__name__}: {exc}")
        sys.exit(2)


def main():
    bad = 0

    # ---- ассеты релиза
    status, body = get(f"https://api.github.com/repos/{OWNER}/{REPO}/releases?per_page=10")
    if status != 200:
        print(f"[NOT MEASURED] /releases HTTP {status}: {body[:200]!r}")
        sys.exit(2)
    releases = json.loads(body.decode("utf-8"))
    print(f"вход: /releases HTTP {status}, релизов={len(releases)}")
    if not releases:
        print("[NOT MEASURED] список релизов пуст")
        sys.exit(2)
    for rel in releases:
        print(f"\nрелиз id={rel['id']} tag={rel['tag_name']} name={rel['name']!r} "
              f"published={rel.get('published_at')} draft={rel['draft']} "
              f"prerelease={rel['prerelease']}")
        for a in rel.get("assets", []):
            print(f"  ассет id={a['id']} name={a['name']} state={a['state']} "
                  f"size={a['size']} Б uploads={a['download_count']} "
                  f"created={a['created_at']} updated={a['updated_at']}")
            print(f"    browser: {a['browser_download_url']}")
            if a["state"] != "uploaded":
                print("    [FAIL] ассет не в состоянии uploaded")
                bad = 1

    # ---- как устроен перезапуск: workflow-файлы и их dispatch-входы
    workflows = ["kit-release.yml", "kit-build.yml"]
    for wf in workflows:
        for ref in ("main", "kit-all"):
            status, body = get(f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{ref}/.github/workflows/{wf}")
            if status != 200:
                continue
            text = body.decode("utf-8", "replace")
            lines = text.splitlines()
            print(f"\nworkflow {wf} @ {ref}: строк={len(lines)}, байт={len(body)}")
            for i, line in enumerate(lines, 1):
                low = line.lower()
                if ("workflow_dispatch" in low or "on:" == line.strip()[:3] or
                        "release" in low and "type: " in low or "inputs:" in low):
                    print(f"  :{i}: {line[:120]}")
            # сохранение для сверки с деревом стенда
            out = pathlib.Path(r"E:\tmp") / f"kit364_{ref}_{wf}"
            out.write_bytes(body)
            print(f"  снимок сохранён: {out} ({len(body)} Б)")
            break

    # ---- локальная сверка: есть ли эти workflow в дереве стенда и совпадают ли байты
    tree = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\.github\workflows")
    print(f"\nдерево стенда: {tree} существует={tree.is_dir()}")
    if tree.is_dir():
        names = sorted(p.name for p in tree.glob("*.yml"))
        print(f"  workflow в дереве ({len(names)}): {', '.join(names)}")
        for wf in workflows:
            raw = tree / wf
            dl = pathlib.Path(r"E:\tmp") / f"kit364_main_{wf}"
            if raw.is_file() and dl.is_file():
                same = raw.read_bytes() == dl.read_bytes()
                print(f"  {wf}: дерево={raw.stat().st_size} Б, GitHub={dl.stat().st_size} Б, "
                      f"байт-в-байт={'ДА' if same else 'НЕТ'}")

    print("\n" + ("ИНВЕНТАРЬ OK" if not bad else "ИНВЕНТАРЬ: есть находки"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
