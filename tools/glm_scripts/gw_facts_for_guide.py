"""Снимает фактуру для gateway-гайда: размеры фронта, маршруты, число тестов, профили.

Всё только из дерева и живых ответов API; ничего не выдумывает.
"""
from __future__ import annotations

import json
import pathlib
import re
import urllib.request

GW = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\gateway")
WEB = GW / "web"


def routes() -> list[str]:
    src = (GW / "server.py").read_text(encoding="utf-8")
    found: list[str] = []
    for m in re.finditer(r'path (?:in|==|\.startswith)\(?([^)\n]+)\)?[^\n]*:', src):
        found.append(m.group(0).strip())
    out = []
    for m in re.finditer(r'"(/[^"]*)"', src):
        if m.group(1) not in out:
            out.append(m.group(1))
    return out


def main() -> int:
    print("== web-файлы ==")
    total = 0
    for p in sorted(WEB.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            total += p.stat().st_size
            print(f"{p.relative_to(GW)} {p.stat().st_size:>8} Б {sum(1 for _ in p.open(encoding='utf-8', errors='replace'))} строк")
    print(f"итого {total} Б")
    print("\n== сервер ==")
    sp = GW / "server.py"
    print(f"server.py {sp.stat().st_size} Б, {sum(1 for _ in sp.open(encoding='utf-8'))} строк")
    print("\n== маршруты (литералы путей) ==")
    print(routes())
    print("\n== config.json ==")
    cfg = json.loads((GW / "config.json").read_text(encoding="utf-8"))
    print("ключи:", sorted(cfg.keys()))
    profs = cfg.get("profiles", [])
    items = list(profs.items()) if isinstance(profs, dict) else [(p.get("slug"), p) for p in profs]
    print(f"профилей: {len(items)}")
    for slug, pr in items[:3]:
        print(" ", slug, json.dumps(pr, ensure_ascii=False)[:220])
    engines = {}
    for _, pr in items:
        engines[pr.get("engine") or pr.get("backend") or "?"] = engines.get(pr.get("engine") or pr.get("backend") or "?", 0) + 1
    print(" по движкам:", engines)
    print(" имена:", sorted(str(p.get("name")) for _, p in items))
    print("\n== python-модули gateway ==")
    for p in sorted(GW.glob("*.py")):
        print(f"{p.name} {p.stat().st_size} Б")
    print("\n== живой шлюз 8083 ==")
    try:
        with urllib.request.urlopen("http://127.0.0.1:8083/admin/api/models", timeout=8) as r:
            d = json.loads(r.read())
        items = d if isinstance(d, list) else d.get("models") or d.get("profiles") or []
        print(f"моделей/профилей в API: {len(items)}; первые:", json.dumps(items[:2], ensure_ascii=False)[:300])
    except Exception as e:  # noqa: BLE001
        print("шлюз не отвечает:", type(e).__name__, e)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
