"""Лог Qoder: какие цифры pp/tg в каком коммите - выборка из логов сессий.

    python qoder_log_fastest_2026-11-19.py [--files A.jsonl B.jsonl] [--selftest] [--top 12]

Зачем отдельная мерка: в журналах grid16-* поле `sha` пустое (мера 19.11 это подтвердила),
носитель точки несёт только имя каталога exe (`build`). Связка «результат <-> коммит» живёт
только в логе сессии: там строки движка вида `read in 150671 ms (924.5 tok/s)` рядом с
`sha`, `head`, именами сборок и `git`-хешами.

Что различает (чтобы вердикт не был догадкой):
  - носитель замера: `sync1622-build-strata`, `build-api-v2` и т. п. - поле `build`;
  - коммит: hex 7..40, взятый из того же фрагмента, с явной подписью источника (sha/head/commit);
  - «без коммита» - отдельная корзина, а не 0.

Выход: таблица лучших pp по семье/окну и JSONL наблюдений. Код возврата
0 - наблюдения сняты; 2 - вход не найден или пуст; 3 - саботаж-контроль красен.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
LOG_DIR = pathlib.Path(r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Fork-gpu-unlock")
OUT_DIR = GLM / "2026-11-19_session"

# Цифра prefill: либо поле журнала "pp": 924.5, либо строка движка "(924.5 tok/s)" с маркером read.
RE_PP_FIELD = re.compile(r'"pp"\s*:\s*(\d{2,5}(?:[.,]\d+)?)')
RE_TG_FIELD = re.compile(r'"tg"\s*:\s*(\d{1,3}(?:[.,]\d+)?)')
RE_ENGINE_LINE = re.compile(r"read in \d+ ms \((\d{2,5}(?:[.,]\d)?) tok/s\), \d+ generated in \d+ ms \((\d{1,3}(?:[.,]\d)?) tok/s\)")
RE_SHA = re.compile(r'(?:sha|head|commit|пин|pin)["\s:=]{1,6}([0-9a-f]{7,40})', re.I)
RE_HEX = re.compile(r"\b[0-9a-f]{7,40}\b")
RE_BUILD = re.compile(r"\b((?:sync\d{4}|kit\d{3}|build-api-v2|engine-v2|mq\d{2})[\w.-]*build-strata|sync\d{4}-build-strata|build-api-v2)\b")
RE_TAG = re.compile(r'"tag"\s*:\s*"([^"]+)"')
RE_WINDOW = re.compile(r'"window"\s*:\s*"([^"]+)"')
RE_FAMILY = re.compile(r'"family"\s*:\s*"([^"]+)"')
RE_STAMP = re.compile(r'"stamp"\s*:\s*"([0-9T:.+-]{10,25})"')


def texts_of(rec: dict) -> list[str]:
    """Все текстовые фрагменты записи: text, tool_result (строка или список), thinking."""
    out: list[str] = []
    msg = rec.get("message") if isinstance(rec.get("message"), dict) else rec

    def walk(node) -> None:
        if isinstance(node, str):
            out.append(node)
        elif isinstance(node, dict):
            for k, v in node.items():
                if k in ("text", "content", "output", "stdout", "result", "command", "prompt"):
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(msg.get("content"))
    return out


def observations(path: pathlib.Path) -> tuple[list[dict], dict]:
    stat = path.stat()
    meta = {"file": path.name, "bytes": stat.st_size, "lines": 0, "skipped": 0}
    obs: list[dict] = []
    if stat.st_size == 0:
        meta["empty"] = True
        return obs, meta
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            meta["lines"] += 1
            try:
                rec = json.loads(line)
            except Exception:
                meta["skipped"] += 1
                continue
            ts = rec.get("timestamp") or rec.get("ts") or ""
            for t in texts_of(rec):
                if len(t) > 4_000_000:
                    t = t[:4_000_000]
                pps = [float(x.replace(",", ".")) for x in RE_PP_FIELD.findall(t)]
                eng = RE_ENGINE_LINE.findall(t)
                if eng:
                    pps += [float(a.replace(",", ".")) for a, b in eng]
                if not pps:
                    continue
                tgs = [float(x.replace(",", ".")) for x in RE_TG_FIELD.findall(t)]
                if eng:
                    tgs += [float(b.replace(",", ".")) for a, b in eng]
                build = RE_BUILD.search(t)
                tag = RE_TAG.search(t)
                win = RE_WINDOW.search(t)
                fam = RE_FAMILY.search(t)
                sha = RE_SHA.search(t)
                hexes = RE_HEX.findall(t)
                obs.append({
                    "file": path.name, "ts": ts, "pp": max(pps), "pp_all": len(pps),
                    "tg": max(tgs) if tgs else None,
                    "build": build.group(1) if build else None,
                    "tag": tag.group(1) if tag else None,
                    "window": win.group(1) if win else None,
                    "family": fam.group(1) if fam else None,
                    "sha_labeled": sha.group(1) if sha else None,
                    "hex_near": hexes[:6],
                })
    return obs, meta


def aggregate(obs: list[dict], top: int) -> str:
    lines = []
    with_sha = [o for o in obs if o["sha_labeled"]]
    no_sha = [o for o in obs if not o["sha_labeled"]]
    lines.append(f"наблюдений с pp: {len(obs)}; из них с подписанным sha: {len(with_sha)}; без sha: {len(no_sha)}")
    if obs:
        best = max(obs, key=lambda o: o["pp"])
        lines.append(f"абсолютный максимум pp: {best['pp']} при tg {best['tg']}, "
                     f"build {best['build']}, sha {best['sha_labeled']}, tag {best['tag']}, "
                     f"окно {best['window']}, время {best['ts']}, файл {best['file']}")
    for key in ("window", "family", "build"):
        groups: dict[str, list[dict]] = {}
        for o in obs:
            groups.setdefault(str(o[key]), []).append(o)
        lines.append(f"--- лучшие по {key} ---")
        for g, items in sorted(groups.items(), key=lambda kv: -max(o["pp"] for o in kv[1]))[:top]:
            b = max(items, key=lambda o: o["pp"])
            lines.append(f"{g}: n={len(items)} max pp {b['pp']} tg {b['tg']} "
                         f"sha {b['sha_labeled']} build {b['build']} ts {b['ts']}")
    return "\n".join(lines)


def selftest(tmp: pathlib.Path) -> int:
    """Саботаж: известный максимум обязан найтись, битая строка не ронять, цифра без коммита - в свою корзину."""
    fake = tmp / "fixture.jsonl"
    body = [
        {"timestamp": "2026-11-16T10:00:00Z", "message": {"content": [
            {"type": "text", "text": '{"tag":"a","pp":900.0,"tg":14.0,"build":"sync1622-build-strata"}'}]}},
        {"timestamp": "2026-11-16T10:01:00Z", "message": {"content": [
            {"type": "tool_result", "content": "strata serve: session 0: prompt 139293 tokens = 0 reused + 139293 "
             "read in 149000 ms (935.5 tok/s), 256 generated in 17000 ms (15.1 tok/s) sha=abc1234def build=sync1622-build-strata"}]}},
        {"timestamp": "2026-11-16T10:02:00Z", "message": {"content": [
            {"type": "text", "text": '{"pp":500.0,"tg":9.0,"build":"sync1911-build-strata"}'}]}},
    ]
    with fake.open("w", encoding="utf-8") as fh:
        for r in body:
            fh.write(json.dumps(r) + "\n")
        fh.write("{ Это не JSON, мерка обязана её пропустить\n")
    obs, meta = observations(fake)
    print(f"саботаж: наблюдений {len(obs)}, строк {meta['lines']}, пропущено {meta['skipped']}")
    if len(obs) != 3 or meta["skipped"] != 1:
        print("ПРОВАЛ: разбор ловит не все три цифры или не считает битую строку"); return 3
    best = max(obs, key=lambda o: o["pp"])
    if best["pp"] != 935.5 or best["sha_labeled"] != "abc1234def" or best["build"] != "sync1622-build-strata":
        print(f"ПРОВАЛ: максимум разобран неверно: {best}"); return 3
    if sum(1 for o in obs if not o["sha_labeled"]) != 2:
        print("ПРОВАЛ: цифры без подписанного sha не попадают в свою корзину"); return 3
    empty = tmp / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    o2, m2 = observations(empty)
    print(f"пустой вход: наблюдений {len(o2)}, флаг empty {m2.get('empty')}")
    if o2 or not m2.get("empty"):
        print("ПРОВАЛ: пустой вход обработан некорректно"); return 3
    print("саботаж-контроль: зелёный")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="*", default=None)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--out", default=str(OUT_DIR / "qoder_fastest_obs_2026-11-19.jsonl"))
    a = ap.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")

    if a.selftest:
        import tempfile
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="qfast-"))
        return selftest(tmp)

    files = [pathlib.Path(f) for f in a.files] if a.files else sorted(
        (p for p in LOG_DIR.glob("*.jsonl") if p.stat().st_size > 50_000_000),
        key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        print(f"ОТКАЗ: логов нет ни в {LOG_DIR}, ни в --files")
        return 2
    all_obs: list[dict] = []
    for f in files:
        if not f.is_file():
            print(f"ОТКАЗ: файл не найден {f}")
            return 2
        obs, meta = observations(f)
        all_obs += obs
        print(f"{f.name}: байт {meta['bytes']:,}, строк {meta['lines']:,}, наблюдений с pp {len(obs)}, битых строк {meta['skipped']}")
    if not all_obs:
        print("ОТКАЗ: ни одного наблюдения pp - проверка не состоялась, а не «цифр нет»")
        return 2
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for o in all_obs:
            fh.write(json.dumps(o, ensure_ascii=False) + "\n")
    print(f"наблюдений записано: {len(all_obs)} в {out}")
    print(aggregate(all_obs, a.top))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
