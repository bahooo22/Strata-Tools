"""Мерка: реестр исходящих писем сеанса по его журналу. Отвечает на вопрос «кто и что реально отправлял»
без пересказа: для каждого вызова отправки даёт время, цель, размер payload, отпечаток и первую строку.

Нужна, когда собеседник говорит «твоё письмо пришло обрезанным»: по этому списку видно, есть ли письмо
вообще в журнале alleged-автора, какого оно размера и кому адресовано. Маркеры и подстроки передаются
аргументами, живые иероглифы не печатаются.

Запуск: PYTHONUTF8=1 python -X utf8 sent_log_scan.py [--session ID] [--since 2026-12-05T12:00]
        [--grep ПОДСТРОКА] [--full]

Режим --where ПОДСТРОКА отвечает на вопрос «откуда строка в журнале»: сводка по паре «роль, поле» с
номером и временем первой записи и с признаком обёртки qoder_delegated_input_sources. Входящая доставка
видна как user + message.content[].text / humanInput.text с обёрткой; собственный текст - assistant.
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
LOG_ROOT = pathlib.Path("C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti")
DEFAULT = "b8bd12b8-6374-404d-a27b-d1937edfbc11"
CJK = re.compile(r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")
SEND_TOOLS = ("send_message_to_chat_session", "create_chat_session", "fork_chat_session")

ap = argparse.ArgumentParser()
ap.add_argument("--session", default=DEFAULT)
ap.add_argument("--since", default="", help="ISO-префикс времени, например 2026-12-05T12:00")
ap.add_argument("--grep", default="", help="печатать только письма, где payload содержит подстроку")
ap.add_argument("--where", default="", help="сводка по паре «роль, поле» для этой подстроки вместо реестра писем")
ap.add_argument("--full", action="store_true", help="печатать длину prompt, а не только payload")
a = ap.parse_args()

hits = [p for p in sorted(LOG_ROOT.glob("%s*.jsonl" % a.session))]
if not hits:
    print("ЖУРНАЛ НЕ НАЙДЕН по префиксу:", a.session, "| каталог:", LOG_ROOT)
    sys.exit(2)
log = hits[0]
raw = log.read_bytes()
print("журнал:", log.name, "|", len(raw), "Б | sha12", hashlib.sha256(raw).hexdigest()[:12])
if a.grep:
    print("вхождений подстроки «%s» в журнале: %d" % (a.grep, raw.decode("utf-8", "replace").count(a.grep)))


def mask(node, needle):
    i = node.find(needle)
    lo = max(0, i - 60)
    win = node[lo:i + len(needle) + 40]
    return "".join("#" if CJK.match(ch) else ch for ch in win).replace("\n", " / ")


if a.where:
    agg = {}
    for n, line in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = rec.get("message") or {}
        role = rec.get("role") or msg.get("role") or rec.get("type") or "-"
        stamp = rec.get("timestamp") or ""
        wrap = "qoder_delegated_input_sources" in line

        def walk(node, where):
            if isinstance(node, str):
                cnt = node.count(a.where)
                if cnt:
                    key = (role, re.sub(r"\[\d+\]", "[]", where).replace(role + ".", "", 1))
                    slot = agg.setdefault(key, [0, 0, n, stamp, 0, []])
                    slot[0] += cnt
                    slot[1] += 1
                    slot[4] += 1 if wrap else 0
                    if len(slot[5]) < 1:
                        slot[5].append((n, mask(node, a.where)))
            elif isinstance(node, dict):
                for k, v in node.items():
                    walk(v, "%s.%s" % (where, k))
            elif isinstance(node, list):
                for i, v in enumerate(node):
                    walk(v, "%s[%d]" % (where, i))

        walk(rec, role)
    total_recs = sum(v[1] for v in agg.values())
    total_hits = sum(v[0] for v in agg.values())
    prompt_hits = sum(v[0] for (role, where), v in agg.items() if where.endswith(".prompt"))
    print("подстрока: %d вхождений в %d парах (роль, поле) | всего записей: %d | в поле prompt исходящего вызова: %d"
          % (total_hits, len(agg), total_recs, prompt_hits))
    for (role, where), (cnt, nrecs, first_n, first_t, wrapped, ctx) in sorted(agg.items(), key=lambda kv: -kv[1][0]):
        print("роль %-11s | поле %-52s | вхождений %5d | записей %4d | с обёрткой %4d | первая %d (%s)"
              % (role, where, cnt, nrecs, wrapped, first_n, first_t[:19]))
        for n, text in ctx:
            print("    запись %d: …%s…" % (n, text[:150]))
    sys.exit(0)

rows = []
for line in raw.decode("utf-8", "replace").splitlines():
    try:
        rec = json.loads(line)
    except json.JSONDecodeError:
        continue
    stamp = rec.get("timestamp") or ""
    for b in (rec.get("message") or {}).get("content") or []:
        if not (isinstance(b, dict) and b.get("type") == "tool_use"):
            continue
        inp = b.get("input") or {}
        name = inp.get("toolName") or b.get("name") or ""
        if not any(t in str(name) for t in SEND_TOOLS):
            continue
        args = inp.get("arguments") if isinstance(inp.get("arguments"), dict) else inp
        if not isinstance(args, dict):
            continue
        payload = json.dumps(args, ensure_ascii=False)
        prompt = args.get("prompt") or ""
        rows.append((stamp, str(name).rsplit("__", 1)[-1], args.get("sessionId") or args.get("squadId") or "-",
                     len(payload.encode("utf-8")), hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12],
                     len(prompt.encode("utf-8")), len(CJK.findall(payload)),
                     prompt.splitlines()[0][:90] if prompt else "-", len(prompt.splitlines()), payload))

if a.since:
    rows = [r for r in rows if r[0] >= a.since]
if a.grep:
    rows = [r for r in rows if a.grep in r[9]]
print("вызовов отправки в окне:", len(rows))
for stamp, tool, target, plen, psha, qlen, cjk, first, qlines, payload in sorted(rows):
    tail = " | prompt %d Б / %d строк" % (qlen, qlines) if a.full else ""
    print("%s | %-28s | цель %s | payload %6d Б %s | CJK %d%s\n        первая строка: %s"
          % (stamp[:19], tool, target[:8], plen, psha, cjk, tail, first))
