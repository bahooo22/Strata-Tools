"""A-ная подготовка слепой сверки #94: эпизоды живого лога и сверка с контрольными числами.

Границы берутся каноническим `human_text` из `docs/parse_inbox.py`. В носитель идут только
хвосты путей (три последних сегмента, без имени пользователя и диска): канонический
`scrub_paths` (`split_chat_export.py:90,103-104`) заменяет путь с диском целиком, поэтому
информативный якорь из него не получить. Тел реплик, вывода инструментов и `thinking` в файле
нет; отрывок реплики печатается в консоль для ручной разметки и в носитель не попадает.

Запуск:
  python -X utf8 plan94_blind_key.py --control                 # свёрка с планом
  python -X utf8 plan94_blind_key.py --emit --pick 20 --out <json>
"""

import argparse
import collections
import hashlib
import json
import os
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:/Projects/Strata-3060Ti/docs")

from parse_inbox import human_text            # noqa: E402  канон предиката сегментации

LOG_A = r"C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti/443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl"

# Контрольные цифры окна A из утверждённого плана (первые 60 001 строка).
CONTROL = {"lines": 60001, "tool_use": 10138, "tool_result": 10134, "thinking": 7241,
           "text": 2932, "is_error": 360, "rejected": 63, "human": 239,
           "exit": {"1": 198, "2": 40, "128": 9, "127": 2, "0": 4166}, "promptIds": 310}

# Канонический scrub_paths съедает путь с диском целиком, поэтому якорь — хвост относительно
# корня проекта (три последних сегмента).
PRIVATE = {p for p in (os.environ.get("USERNAME", ""), "eXample") if p}
ENVELOPE = "<qoder_delegated_input_sources>"
CJK = re.compile("[\\u3000-\\u303f\\u3040-\\u30ff\\u4e00-\\u9fff]")


def anchor_tail(raw: str) -> str:
    segs = [s for s in str(raw).replace("\\", "/").split("/") if s]
    if segs and re.fullmatch(r"[A-Za-z]:", segs[0]):
        segs = segs[1:]
    tail = "/".join(segs[-3:])
    return tail if tail and not any(p.lower() in tail.lower() for p in PRIVATE) else "[скрыто]"


def blocks(rec):
    msg = rec.get("message") or {}
    content = msg.get("content")
    return content if isinstance(content, list) else []


def blank(session="", uuid="", line_no=-1, head_text="", kind="head"):
    return {"kind": kind, "start_line": line_no, "session": session, "uuid": uuid,
            "head": head_text, "assistant": 0, "thinking": 0, "tool_use": 0, "tool_result": 0,
            "exit": collections.Counter(), "is_error": 0, "rejected": 0,
            "tools": collections.Counter(), "mutations": 0, "add_del": 0,
            "anchors": collections.Counter(), "tails": collections.Counter(),
            "final_text_chars": 0}


def new_agg():
    return {"lines": 0, "tool_use": 0, "tool_result": 0, "thinking": 0, "text": 0,
            "is_error": 0, "rejected": 0, "human": 0, "exit": collections.Counter(),
            "promptIds": set(), "boundary_env": 0, "boundary_cjk": 0, "boundary_plain": 0}


def note_anchor(ep, raw):
    ep["anchors"][str(raw)] += 1
    ep["tails"][anchor_tail(str(raw))] += 1


def feed(ep, rec, agg):
    role = rec.get("role") or rec.get("type") or ""
    tur = rec.get("toolUseResult")
    if isinstance(tur, dict):
        if "exitCode" in tur:
            code = str(tur.get("exitCode"))
            ep["exit"][code] += 1
            agg["exit"][code] += 1
        if tur.get("status") == "rejected":
            ep["rejected"] += 1
            agg["rejected"] += 1
        fp = tur.get("file_path")
        if fp:
            ep["mutations"] += 1
            note_anchor(ep, fp)
            ep["add_del"] += int(tur.get("additions") or 0) + int(tur.get("deletions") or 0)
    for b in blocks(rec):
        if not isinstance(b, dict):
            continue
        kind = b.get("type")
        if kind == "thinking":
            ep["thinking"] += 1
            agg["thinking"] += 1
        elif kind == "tool_use":
            ep["tool_use"] += 1
            agg["tool_use"] += 1
            ep["tools"][str(b.get("name"))] += 1
            inp = b.get("input") if isinstance(b.get("input"), dict) else {}
            fp = inp.get("file_path") or inp.get("path")
            if fp:
                note_anchor(ep, fp)
        elif kind == "tool_result":
            ep["tool_result"] += 1
            agg["tool_result"] += 1
            if b.get("is_error"):
                ep["is_error"] += 1
                agg["is_error"] += 1
        elif kind == "text":
            ep["final_text_chars"] = len(b.get("text") or "")
            agg["text"] += 1
    if role == "assistant":
        ep["assistant"] += 1
    if rec.get("is_error"):
        ep["is_error"] += 1
        agg["is_error"] += 1
    if isinstance(rec.get("promptId"), str):
        agg["promptIds"].add(rec["promptId"])


def scan(path, limit):
    agg = new_agg()
    eps = [blank(head_text="", kind="head")]
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for i, line in enumerate(fh):
            if i >= limit:
                break
            agg["lines"] += 1
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(rec, dict):
                continue
            ht = human_text(rec)
            if ht:
                agg["human"] += 1
                if ENVELOPE in ht:
                    agg["boundary_env"] += 1
                elif CJK.search(ht[:300]):
                    agg["boundary_cjk"] += 1
                else:
                    agg["boundary_plain"] += 1
                eps.append(blank(rec.get("sessionId") or "", rec.get("uuid") or "", i, ht,
                                 kind="episode"))
                feed(eps[-1], rec, agg)
                continue
            feed(eps[-1], rec, agg)
    return eps[0], eps[1:], agg


def qualifies(ep):
    e1 = any(k in ep["exit"] for k in ("1", "2", "127", "128"))
    return ep["thinking"] >= 1 and ep["tool_use"] >= 2 and (e1 or ep["is_error"]) \
        and ep["final_text_chars"] > 0


def boundary_kind(head: str) -> str:
    if ENVELOPE in head:
        return "конверт"
    return "надстрочник-CJK" if CJK.search(head[:300]) else "реплика"


def report_control(eps, agg):
    print(f"строк прочитано {agg['lines']} (план {CONTROL['lines']})")
    for key in ("tool_use", "tool_result", "thinking", "text", "is_error", "rejected", "human"):
        got, want = agg[key], CONTROL[key]
        print(f"{'OK  ' if got == want else 'РАСХОЖДЕНИЕ'} | {key}: снято {got}, план {want}")
    exit_diff = [(k, agg["exit"].get(k, 0), v) for k, v in CONTROL["exit"].items()
                 if agg["exit"].get(k, 0) != v]
    print(f"exitCode: снято {dict(agg['exit'])} | расхождений {len(exit_diff)} {exit_diff}")
    pid = len(agg["promptIds"])
    print(f"{'OK  ' if pid == CONTROL['promptIds'] else 'РАСХОЖДЕНИЕ'} | promptId: снято {pid}, "
          f"план {CONTROL['promptIds']}")
    good = [e for e in eps if qualifies(e)]
    plain = [e for e in good if boundary_kind(e["head"]) == "реплика"]
    print(f"границы эпизода: обычных {agg['boundary_plain']}, конверт делегирования "
          f"{agg['boundary_env']}, надстрочник с CJK {agg['boundary_cjk']}; "
          f"эпизодов {len(eps)}, годных по порогу карточки {len(good)}, "
          f"из них с обычной границей {len(plain)}")
    open_ep = eps[-1] if eps else None
    if open_ep:
        print(f"хвост (не публикуется): строк {open_ep['tool_use'] + open_ep['tool_result']} "
              f"инструментальных, инструмент-циклов {open_ep['tool_use']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--control", action="store_true")
    ap.add_argument("--emit", action="store_true")
    ap.add_argument("--log", default=LOG_A)
    ap.add_argument("--limit", type=int, default=60001)
    ap.add_argument("--pick", type=int, default=20)
    ap.add_argument("--include-injected", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()

    head, eps, agg = scan(a.log, a.limit)
    if a.control:
        report_control(eps, agg)
        return 0
    pool = [e for e in eps[:-1] if qualifies(e)
            and (a.include_injected or boundary_kind(e["head"]) == "реплика")]
    print(f"эпизодов {len(eps)}, годных по порогу карточки {len(pool)}"
          f"{' (все границы)' if a.include_injected else ' (только обычная реплика человека)'}")
    if len(pool) < a.pick:
        print(f"ЗАМЕЧАНИЕ | годных {len(pool)} меньше запрошенных {a.pick}: "
              f"носитель укорочен, дубли не разводятся")
    step = max(1, len(pool) // a.pick) if a.pick else 1
    chosen = [pool[min(len(pool) - 1, k * step)]
              for k in range(min(a.pick, len(pool)))] if pool else []
    rows = []
    for n, e in enumerate(chosen, 1):
        cid = hashlib.sha256((e["session"] + "\0" + e["uuid"]).encode("utf-8")).hexdigest()[:16]
        kind = boundary_kind(e["head"])
        rows.append({"n": n, "chunk_id": cid, "start_line": e["start_line"],
                     "boundary": kind, "assistant": e["assistant"], "thinking": e["thinking"],
                     "tool_use": e["tool_use"], "tool_result": e["tool_result"],
                     "exitCodes": dict(e["exit"]), "is_error": e["is_error"],
                     "rejected": e["rejected"], "mutations": e["mutations"],
                     "add_del": e["add_del"], "final_text_chars": e["final_text_chars"],
                     "tools": dict(e["tools"].most_common(6)),
                     "anchor_tails": [f"{p} x{c}" for p, c in e["tails"].most_common(4)],
                     "project": "", "topic": [], "outcome_class": "", "note": ""})
        print(f"{n:2} {cid} строка {e['start_line']:6} {kind:15} ход {e['assistant']:5} "
              f"think {e['thinking']:4} tool {e['tool_use']:5} err {e['is_error']:3} "
              f"rej {e['rejected']:2} mut {e['mutations']:4} +/- {e['add_del']:6} "
              f"вых {dict(e['exit'])} | {e['head'][:90]!r}")
        for anc, c in e["anchors"].most_common(3):
            print(f"      сырой якорь x{c}: {anc[:130]} -> хвост {anchor_tail(anc)}")
    if a.emit and a.out:
        LABEL_KEYS = {"project", "topic", "outcome_class", "note", "signal"}
        clean = [{k: v for k, v in r.items() if k not in LABEL_KEYS} for r in rows]
        text = json.dumps(clean, ensure_ascii=False, indent=1) + "\n"
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        d = pathlib.Path(a.out).read_bytes()
        back = json.loads(d.decode("utf-8"))
        leaked = sorted({k for r in back for k in r if k in LABEL_KEYS})
        marks = sum(d.count(m) for m in (b"eXample", b"Users", b"_work_with_llm", b"file:///"))
        print(f"носитель: {a.out} байт {len(d)} sha {hashlib.sha256(d).hexdigest()[:12]} "
              f"записей {len(rows)} приватных маркеров {marks} "
              f"слепота: меток в носителе {'НЕТ' if not leaked else 'РАСХОЖДЕНИЕ ' + ','.join(leaked)}")
    return 0


raise SystemExit(main())
