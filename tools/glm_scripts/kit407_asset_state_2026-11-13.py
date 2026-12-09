"""Снимок состояния ассета релиза и сравнение с прежним снимком.

Зачем: прогон 12 перезапишет ассет тем же комплектом (бинарники совпадают по ревизиям - kit402),
и доказательством перезаписи служит не цвет шага, а поля ассета: размер, state, updated_at.
Снимок кладётся в JSON, повторный вызов печатает дельту против прежнего файла.

Коды: 2 - токен не получен или релиз не читается (проверка не состоялась);
1 - ассетов не ровно один либо state != uploaded; 0 - снимок снят (и, если был прежний, дельта показана).
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
TAG = "kit-2026-11-13"
SNAP = r"E:/tmp/kit407_asset_state.json"


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    req = urllib.request.Request("%s/repos/%s/releases/tags/%s" % (API, REPO, TAG), headers={
        "User-Agent": "kit-asset-state", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            rel = json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s - релиз не читается" % e.code)
        return 2
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %r" % (e,))
        return 2
    assets = rel.get("assets") or []
    print("релиз id=%s tag=%s published=%s ассетов=%d"
          % (rel.get("id"), rel.get("tag_name"), rel.get("published_at"), len(assets)))
    if len(assets) != 1:
        print("ВНИМАНИЕ: ассетов %d, ожидался один" % len(assets))
        return 1
    a = assets[0]
    cur = {k: a.get(k) for k in ("id", "name", "size", "state", "content_type",
                                 "created_at", "updated_at", "download_count")}
    print("ассет id=%(id)s имя=%(name)s" % cur)
    print("      size=%(size)s state=%(state)s type=%(content_type)s" % cur)
    print("      создан=%(created_at)s обновлён=%(updated_at)s скачиваний=%(download_count)s" % cur)
    prev = None
    if os.path.exists(SNAP):
        try:
            with open(SNAP, encoding="utf-8") as fh:
                prev = json.load(fh)
        except (OSError, ValueError) as e:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прежний снимок не читается (%r)" % (e,))
            return 2
    if prev:
        for k in ("size", "state", "updated_at", "download_count"):
            same = "то же" if prev.get(k) == cur.get(k) else "ИЗМЕНИЛОСЬ"
            print("  %-15s было %s -> стало %s [%s]" % (k, prev.get(k), cur.get(k), same))
        print("дельта размера: %s байт"
              % ((cur.get("size") or 0) - (prev.get("size") or 0)))
    else:
        print("прежнего снимка нет - это базовый снимок «до»")
    with open(SNAP, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(cur, fh, ensure_ascii=False, indent=1)
    print("снимок сохранён: %s" % SNAP)
    if cur["state"] != "uploaded":
        print("ВНИМАНИЕ: state=%s - ассет не готов к загрузке" % cur["state"])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
