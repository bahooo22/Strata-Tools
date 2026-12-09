r"""Какие оптимизации мы написали: инвентарь по полной истории диалога (JSONL Qoder).

    python -X utf8 optimizations_from_history_2026-11-17.py [--out <json>] [--md <черновик>]
    python -X utf8 optimizations_from_history_2026-11-17.py --selftest

Меряет ДВЕ поверхности, а не пересказ памяти:
  1. инвентарь патчей - каждое событие Write/Edit/MultiEdit по файлу *.patch в истории
     (имя, первое/последнее время, число событий, каталог);
  2. упоминания оптимизаций по маркерам (имена патчей, env-ручки STRATA_*, термины ядер) -
     счётчик, первое/последнее время, роли, до двух коротких цитат.

Почему потоково и с предфильтром: файлы истории 1.2 и 1.4 ГБ, основная масса - tool_result
с содержимым файлов. Строка разбирается json.loads ТОЛЬКО если в ней есть ASCII-маркер или
".patch"; иначе пропускается. Русские термины в bucket-regex ловятся уже в разобранном тексте
(в сырой строке они могут быть экранированы как \uXXXX) - это ограничение меры, не дефект.

tool_result не читается намеренно: там чужое содержимое файлов, а не наши решения.
Цитаты с CJK не печатаются (счётчик таких цитат ведётся отдельно) - требование к отчётам.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone

SCRIPTS = pathlib.Path(__file__).resolve().parent
PROJ = pathlib.Path(r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Fork-gpu-unlock")
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session")
DEFAULT_FILES = [PROJ / "211f8688-a11f-4b8f-ba1c-23d9f6b9a227.jsonl",
                 PROJ / "5b52012a-6894-4e1d-bccd-1abd4b63e6eb.jsonl"]

# Имя оптимизации -> regex по тексту сообщения/команде.
BUCKETS: dict[str, str] = {
    "super-chunk (главы промпта, N×2048)": r"super[-_ ]?chunk|SUPER_CHUNK|xsuper|hsuper",
    "FA mma / flash attention (4x32)": r"fa[-_]mma|m16n8k16|flash[- ]attention|FA-пилот|FA пилот",
    "FA плитка 8x16 / kPad": r"8x16|FA_TILE|kPad|k8x16",
    "FA double-buffer Q (qdouble)": r"qdouble|double[- ]buffer",
    "FA регистры Q (qregs)": r"qregs",
    "FA на q4_0 KV (fa-q40)": r"fa[-_]q40|FA_Q40",
    "lazy-att (ленивое внимание)": r"lazy[-_ ]att|att_lazy",
    "kv-alias": r"kv[-_ ]alias|kv_alias",
    "MTP last-only": r"mtp[-_ ]last[-_ ]only|MTP_LAST_ONLY|last-only",
    "MTP / spec draft (черновик)": r"\bMTP\b|batch[-_]mtp|mtp[-_]q4|spec[-_]min[-_]p|draft[-_]fallback",
    "hybrid-rows (гибридные строки)": r"hybrid[-_ ]rows|HYBRID_ROWS",
    "пиннинг host-слоёв": r"пиннинг|pinning|pinned|cudaHostRegister|host[-_]layers",
    "CPU-пул / pool-cores": r"cpu[-_ ]pool|CPU[- ]пул|pool[-_]cores|pool[-_]workers|aux[-_]cpus",
    "large pages / AWE": r"large[-_ ]pages|LargePage|\bAWE\b",
    "Q2_K через MMQ (whitelist)": r"Q2_K|whitelist|белый список|NO_MMQ",
    "MMQ / trellis overlay": r"STRATA_MMQ|trellis|tq[-_]overlay|\bMMQ\b",
    "KQ split": r"KQ_SPLIT|kq[-_]split",
    "GU swiglu": r"GU_SWIGLU|swiglu",
    "prefill copy dedupe / event every": r"PREFILL_COPY|COPY_WAIT_DEDUPE|COPY_EVENT_EVERY",
    "old kernels / old rope / old part": r"OLD_KERNELS|OLD_ROPE|OLD_PART|OLD_IQ_MMVQ",
    "expert-cache / mmap-experts": r"expert[-_]cache|mmap[-_]experts|EXPERT_CACHE",
    "vram-elastic / resident-budget": r"vram[-_]elastic|resident[-_]budget|VRAM_ELASTIC",
    "att-mb / vram-reserve-mib": r"att[-_]mb|ATT_MB|vram[-_]reserve|VRAM_RESERVE",
    "prefill-pipe / adapt-async / ple-io": r"prefill[-_]pipe|adapt[-_]async|PLE_IO|ple[-_]io",
    "layer-split / peer-device": r"layer[-_]split|peer[-_]device|LAYER_SPLIT",
    "super-decode / dump-state": r"super[-_]decode|DUMP_STATE",
    "engine-priority": r"ENGINE_PRIORITY|engine[-_]priority",
    "KV wh / kv-type q4_0": r"KV_WH|kv[-_]type|\bctk\b|\bctv\b",
    "chunk / batch оси": r"STRATA_Q36_CHUNK|--chunk\b|--batch\b",
    "experimental SM60": r"EXPERIMENTAL_SM60",
    "lookup-chain / lookup-max-t": r"lookup[-_]chain|lookup[-_]max[-_]t|LOOKUP_MAX",
    "llama n-cpu-moe": r"n[-_]cpu[-_]moe|ncmoe|nc[-_]moe",
    "llama load-mode / unbuffered revert": r"load[-_]mode|unbuffered|d9eed0832|26014",
    "serve oom-mib": r"oom[-_]mib|OOM_MIB|pr-serve-oom-mib",
    "fit_max_tokens / CTX_SLACK": r"fit_max_tokens|CTX_SLACK",
    "q4k down / experts up (модельный)": r"q4k[-_]down|experts[-_]up|heretic[-_]down",
}
CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")


CLASS_RX = re.compile(r"\[-_ \]\?|\[-_\]\?|\[-_ \]|\[-_\]")


def expand_alt(alt: str) -> list[str]:
    """Раскрывает классы разделителей в конкретные литералы: kv[-_ ]alias -> kv-alias/kv_alias/kv alias."""
    m = CLASS_RX.search(alt)
    if not m:
        return [alt]
    cls = m.group(0)
    opts = ["-", "_"] + ([" "] if " " in cls else []) + ([""] if cls.endswith("?") else [])
    out: list[str] = []
    for sep in opts:
        out.extend(expand_alt(alt[:m.start()] + sep + alt[m.end():]))
    return out


def build_hint() -> re.Pattern:
    """Предфильтр по сырой строке: литеральные маркеры с буквенными границами.

    Три ловушки, из-за которых наивный предфильтр либо разбирает почти всё, либо теряет маркеры:
      1. склейка самих regex даёт пустую альтернативу там, где маркер целиком кириллический
         (ascii-ignore съедает слово) - пустая альтернатива матчит любую строку;
      2. короткое слово без границ: "FA" ловит "false" в каждом tool_result, и мера
         разбирает 2.6 ГБ вместо наших сообщений;
      3. граница перед литералом, начинающимся с точки/дефиса: ".patch" с lookbehind по букве
         не находит "x.patch", а нераскрытый класс "[-_ ]" теряет "kv-alias".
    Границы ставим только там, где край литерала - буква.
    """
    lits = {".patch"}
    for pat in BUCKETS.values():
        for alt in pat.split("|"):
            for cand in expand_alt(alt.replace(r"\b", "")):
                if not cand or re.search(r"[^\x20-\x7e]", cand):
                    continue
                if re.search(r"[\[\]\\()*+.^$?{}]", cand):
                    continue
                if len(cand.strip("-_ ")) < 2:
                    continue
                lits.add(cand)
    parts = []
    for s in sorted(lits, key=lambda x: (-len(x), x)):
        pre = r"(?<![A-Za-z])" if s[0].isalpha() else ""
        post = r"(?![A-Za-z])" if s[-1].isalpha() else ""
        parts.append(pre + re.escape(s) + post)
    return re.compile("|".join(parts).encode("ascii"), re.I)


ASCII_HINT = build_hint()
PATCH_TOOL = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
PATCH_RX = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_\-.\\/]*\.patch", re.I)


def note_patch(patches: dict, raw_path: str, stamp: str, role: str, tool: str, source: str) -> None:
    """Патчи рождаются и командами git (diff/format-patch/apply), а не только Write.

    Ключ - basename: один и тот же патч лежит в prep2/, glm/<дата>_session/ и pr-fixes/.
    Источник события считаем раздельно: write (инструмент), cmd (команда), text (упоминание).
    """
    base = re.split(r"[\\/]", raw_path)[-1]
    p = patches.setdefault(base, {"events": 0, "write": 0, "cmd": 0, "text": 0,
                                  "first": stamp, "last": stamp,
                                  "tools": set(), "roles": set(), "paths": set()})
    p["events"] += 1
    p[source if source in ("write", "cmd", "text") else "cmd"] += 1
    p["tools"].add(tool)
    p["roles"].add(role)
    if len(p["paths"]) < 4:
        p["paths"].add(raw_path)
    if stamp:
        p["first"] = min(p["first"] or stamp, stamp)
        p["last"] = max(p["last"] or stamp, stamp)


def load_scanner():
    """text_of/parse_ts берём из своего же сканера окна, а не пишем копию разбора."""
    path = SCRIPTS / "scan_jsonl_window.py"
    spec = importlib.util.spec_from_file_location("scan_jsonl_window_reuse", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"не загружается {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def parts_of(rec: dict):
    """Только наши тексты и tool_use; tool_result (чужое содержимое файлов) не читаем."""
    msg = rec.get("message") or {}
    content = msg.get("content")
    role = msg.get("role") or rec.get("type") or "?"
    if isinstance(content, str):
        yield role, "text", content, None
        return
    for part in content or []:
        if not isinstance(part, dict):
            continue
        kind = part.get("type")
        if kind == "text":
            yield role, "text", part.get("text") or "", None
        elif kind == "tool_use":
            name = part.get("name") or ""
            inp = part.get("input") or {}
            if not isinstance(inp, dict):
                continue
            if name in PATCH_TOOL:
                yield role, "patch", str(inp.get("file_path") or ""), name
            elif name in ("Bash", "Grep", "Glob"):
                yield role, "cmd", str(inp.get("command") or inp.get("pattern") or ""), name


def stamp_of(sc, ts) -> str:
    """Время записи: в истории встречаются и ISO-строка, и число (epoch в с или мс)."""
    if isinstance(ts, str) and ts:
        try:
            return sc.parse_ts(ts).isoformat(timespec="seconds")
        except (ValueError, TypeError):
            return ts
    if isinstance(ts, (int, float)) and ts > 0:
        sec = ts / 1000.0 if ts > 1e11 else float(ts)
        try:
            return datetime.fromtimestamp(sec, tz=timezone.utc).isoformat(timespec="seconds")
        except (OverflowError, OSError, ValueError):
            return str(ts)
    return ""


def scan(files: list[pathlib.Path], max_snip: int = 2, progress: int = 200000) -> dict:
    sc = load_scanner()
    rx = {k: re.compile(v, re.I) for k, v in BUCKETS.items()}
    patches: dict[str, dict] = {}
    buckets: dict[str, dict] = {}
    stats = {"lines": 0, "parsed": 0, "skipped_cjk_snips": 0, "files": []}
    for path in files:
        if not path.is_file():
            stats["files"].append({"path": str(path), "error": "нет файла"})
            continue
        size = path.stat().st_size
        n = 0
        with path.open("rb") as fh:
            for raw in fh:
                n += 1
                stats["lines"] += 1
                if progress and n % progress == 0:
                    print(f"  {path.name}: строк {n}, разобрано {stats['parsed']}", flush=True)
                if not ASCII_HINT.search(raw):
                    continue
                try:
                    rec = json.loads(raw.decode("utf-8", "replace"))
                except (json.JSONDecodeError, ValueError):
                    continue
                stats["parsed"] += 1
                ts = rec.get("timestamp")
                stamp = stamp_of(sc, ts)
                for role, kind, text, tool in parts_of(rec):
                    if not text:
                        continue
                    if kind == "patch":
                        if text.lower().endswith(".patch"):
                            note_patch(patches, text, stamp, role, tool or "?", "write")
                        continue
                    for m in PATCH_RX.finditer(text):
                        note_patch(patches, m.group(0), stamp, role, tool or kind, kind)
                    for name, r in rx.items():
                        m = r.search(text)
                        if not m:
                            continue
                        b = buckets.setdefault(name, {"hits": 0, "first": stamp, "last": stamp,
                                                      "roles": defaultdict(int), "snips": []})
                        b["hits"] += 1
                        b["roles"][role] += 1
                        if stamp:
                            b["first"] = min(b["first"] or stamp, stamp)
                            b["last"] = max(b["last"] or stamp, stamp)
                        if len(b["snips"]) < max_snip:
                            lo = max(0, m.start() - 90)
                            snip = " ".join(text[lo:m.end() + 130].split())
                            if CJK.search(snip):
                                stats["skipped_cjk_snips"] += 1
                            else:
                                b["snips"].append({"stamp": stamp, "role": role, "text": snip[:240]})
        stats["files"].append({"path": str(path), "bytes": size, "lines": n})
    for p in patches.values():
        p["tools"] = sorted(p["tools"])
        p["roles"] = sorted(p["roles"])
        p["paths"] = sorted(p["paths"])
    for b in buckets.values():
        b["roles"] = dict(b["roles"])
    return {"stats": stats, "patches": patches, "buckets": buckets}


def probe(files: list[pathlib.Path], limit: int = 12) -> int:
    """Разведка схемы: как в JSONL Qoder лежит вызов инструмента и путь файла.

    Инвентарь патчей дал 0 при заведомо написанных .patch - значит предположение о полях
    name/input неверно. Печатаем ключи записи и частей, а не содержимое (строки бывают в МБ).
    """
    part_types: dict[str, int] = defaultdict(int)
    tool_fields: dict[str, int] = defaultdict(int)
    rec_types: dict[str, int] = defaultdict(int)
    shown = 0
    for path in files:
        if not path.is_file():
            continue
        with path.open("rb") as fh:
            for raw in fh:
                if b".patch" not in raw:
                    continue
                try:
                    rec = json.loads(raw.decode("utf-8", "replace"))
                except (json.JSONDecodeError, ValueError):
                    continue
                rec_types[str(rec.get("type"))] += 1
                msg = rec.get("message") or {}
                content = msg.get("content")
                if not isinstance(content, list):
                    continue
                for part in content:
                    if not isinstance(part, dict):
                        continue
                    kind = str(part.get("type"))
                    part_types[kind] += 1
                    if kind in ("text", "tool_result", "thinking"):
                        continue
                    for k in part:
                        tool_fields[f"{kind}.{k}"] += 1
                    if shown < limit:
                        shown += 1
                        slim = {k: (str(v)[:160] if not isinstance(v, dict) else
                                    {kk: str(vv)[:120] for kk, vv in list(v.items())[:8]})
                                for k, v in part.items() if k != "input"}
                        inp = part.get("input")
                        if isinstance(inp, dict):
                            slim["input_keys"] = sorted(inp)[:12]
                            slim["file_path"] = str(inp.get("file_path") or "")[:160]
                        print(f"[{path.name[:8]}] rec.type={rec.get('type')} role={msg.get('role')} "
                              f"part={json.dumps(slim, ensure_ascii=False)[:700]}", flush=True)
    print("\nтипы записей:", dict(rec_types))
    print("типы частей:", dict(part_types))
    print("поля частей:", dict(sorted(tool_fields.items(), key=lambda kv: -kv[1])[:40]))
    return 0


def selftest() -> int:
    """Саботаж: без предфильтра мера молча потеряла бы патчи, а CJK-цитата не должна печататься."""
    import tempfile
    checks: dict[str, bool] = {}
    with tempfile.TemporaryDirectory(prefix="opt-hist-") as td:
        f = pathlib.Path(td) / "h.jsonl"
        rows = [
            {"timestamp": "2026-11-05T10:00:00Z", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "name": "Write", "input": {"file_path": r"E:\glm\prep2\fa-qregs.patch"}}]}},
            {"timestamp": "2026-11-05T11:00:00Z", "message": {"role": "assistant", "content": [
                {"type": "text", "text": "super-chunk N=8 дал +10.6 % pp, STRATA_Q36_SUPER_CHUNK=8"}]}},
            {"timestamp": "2026-11-05T12:00:00Z", "message": {"role": "user", "content": [
                {"type": "tool_result", "content": "fa-qregs super-chunk " * 5000}]}},
            {"timestamp": "2026-11-05T13:00:00Z", "message": {"role": "assistant", "content": [
                {"type": "text", "text": "проверка " + chr(0x90E8) + chr(0x5206) + " super-chunk"}]}},
            {"timestamp": "2026-11-05T14:00:00Z", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "name": "Bash",
                 "input": {"command": "git diff > E:/glm/prep2/fa-qregs.patch"}}]}},
            {"timestamp": 1762340000000, "message": {"role": "assistant", "content": [
                {"type": "text", "text": "kv-alias применён побайтово"}]}},
            "не json вообще super-chunk",
        ]
        f.write_text("\n".join(json.dumps(r, ensure_ascii=False) if isinstance(r, dict) else r
                               for r in rows) + "\n", encoding="utf-8")
        got = scan([f], max_snip=2, progress=0)
        checks["patch_found"] = any(k.endswith("fa-qregs.patch") for k in got["patches"])
        checks["patch_events"] = sum(p["events"] for p in got["patches"].values()) == 2
        pv = list(got["patches"].values())[0]
        checks["patch_sources"] = (pv["write"], pv["cmd"], pv["text"]) == (1, 1, 0)
        b = got["buckets"].get("super-chunk (главы промпта, N×2048)") or {}
        checks["bucket_hits"] = b.get("hits", 0) == 2
        checks["tool_result_ignored"] = b.get("hits", 0) == 2
        checks["cjk_snip_skipped"] = got["stats"]["skipped_cjk_snips"] >= 1
        checks["bad_json_skipped"] = got["stats"]["parsed"] == 6
        checks["int_timestamp_parsed"] = (got["buckets"].get("kv-alias") or {}).get(
            "first", "").startswith("2025-")
        checks["missing_file_reported"] = bool(scan([pathlib.Path(td) / "нет.jsonl"], progress=0)
                                               ["stats"]["files"][0].get("error"))
        checks["hint_no_empty_alternative"] = ASCII_HINT.search(
            "посторонняя строка без маркеров".encode("utf-8")) is None
        checks["hint_catches_patch"] = ASCII_HINT.search(b'"file_path":"x.patch"') is not None
        checks["hint_rejects_false"] = ASCII_HINT.search(
            b'{"type":"tool_result","content":"false false cache state engine"}') is None
        checks["hint_catches_marker"] = ASCII_HINT.search(b"STRATA_Q36_SUPER_CHUNK=8") is not None
        checks["hint_catches_hyphen"] = ASCII_HINT.search(b"super-chunk N=8") is not None
    ok = all(checks.values())
    print("optimizations_from_history:", "ok" if ok else "FAIL", "|",
          " ".join(f"{k}={v}" for k, v in checks.items()))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*", help="JSONL истории; по умолчанию два больших диалога")
    ap.add_argument("--out", default=str(SESS / "optimizations-history-2026-11-17.json"))
    ap.add_argument("--max-snips", type=int, default=2)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--probe", type=int, default=0, metavar="N",
                    help="разведка схемы вызовов инструмента: показать N записей с .patch")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if a.selftest:
        return selftest()
    files = [pathlib.Path(p) for p in a.files] if a.files else DEFAULT_FILES
    if a.probe:
        return probe(files, limit=a.probe)
    print("=== скан истории ===", flush=True)
    for f in files:
        print(f"  {f} ({f.stat().st_size if f.is_file() else 0} Б)", flush=True)
    got = scan(files, max_snip=a.max_snips)
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
    st = got["stats"]
    print(f"\nстрок всего {st['lines']}, разобрано {st['parsed']}, CJK-цитат пропущено {st['skipped_cjk_snips']}")
    print(f"\n=== инвентарь патчей: {len(got['patches'])} ===")
    for name, p in sorted(got["patches"].items(), key=lambda kv: kv[1]["first"]):
        print(f"  {p['first'][:16]} .. {p['last'][:16]}  x{p['events']:<4} "
              f"(write {p['write']}, cmd {p['cmd']}, text {p['text']})  {name}")
    print(f"\n=== упоминания оптимизаций: {len(got['buckets'])} ===")
    for name, b in sorted(got["buckets"].items(), key=lambda kv: -kv[1]["hits"]):
        print(f"  {b['hits']:<6} {b['first'][:10]} .. {b['last'][:10]}  {name}")
    print(f"\njson: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())