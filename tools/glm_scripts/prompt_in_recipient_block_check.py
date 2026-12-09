"""Проверка «площадь отправителя -> площадь получателя»: фактический prompt целиком лежит в текстовом блоке получателя.

Отличие от letter_vs_recipient_log_check.py: носителем сравнения служит не файл,
а строка prompt из журнала отправителя, извлечённая по номеру записи. Это меряет
канал доставки без посредника-файла и даёт надбавку конверта в обе стороны.

Вызов:
    python -X utf8 prompt_in_recipient_block_check.py \
        --sender SESSION_ID --sender-needle "..." --recipient SESSION_ID --needle "..."

Отправка ищется в журнале отправителя по подстроке prompt, а не по номеру строки:
текстовая и байтовая индексация строк расходятся на CR без LF.
Сессии ищутся в каталоге журналов Qoder по префиксу идентификатора.
"""

import argparse
import json
import pathlib

LOG_ROOT = pathlib.Path(
    "C:/Users/eXample/.qoder/projects/"
    "E--eXample-Documents-Source-Github-Strata-3060Ti"
)


def journal(session: str) -> pathlib.Path:
    hits = sorted(LOG_ROOT.glob(f"{session}*.jsonl"))
    if len(hits) != 1:
        raise SystemExit(f"журнал для {session}: найдено {len(hits)}")
    return hits[0]


def records(path: pathlib.Path) -> list:
    return [json.loads(line) for line in path.read_bytes().split(b"\n") if line.strip()]


def find_prompt(body: dict) -> str | None:
    """prompt лежит прямо в input обычной отправки и в input.arguments у mcp_call."""
    direct = body.get("prompt")
    if isinstance(direct, str):
        return direct
    args = body.get("arguments")
    if isinstance(args, dict) and isinstance(args.get("prompt"), str):
        return args["prompt"]
    return None


def prompt_at(path: pathlib.Path, needle: str) -> list:
    out = []
    for line_no, raw in enumerate(open(path, "rb"), 1):
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError:
            continue
        msg = rec.get("message") or {}
        if msg.get("role") != "assistant":
            continue
        for part in parts(msg):
            if part.get("type") != "tool_use":
                continue
            prompt = find_prompt(part.get("input") or {})
            if prompt and needle in prompt:
                out.append((line_no, rec.get("timestamp", "?"), prompt))
    return out


def parts(msg: dict) -> list:
    """Контент бывает списком блоков, а бывает голой строкой — приводим к списку словарей."""
    body = msg.get("content")
    if isinstance(body, str):
        return [{"type": "text", "text": body}]
    return [p for p in body or [] if isinstance(p, dict)]


def user_blocks(path: pathlib.Path, needle: str) -> list:
    out = []
    for rec in records(path):
        msg = rec.get("message") or {}
        if msg.get("role") != "user":
            continue
        for part in parts(msg):
            if part.get("type") != "text":
                continue
            text = part.get("text") or ""
            if needle in text:
                out.append((rec.get("timestamp", "?"), text))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sender", required=True)
    ap.add_argument("--sender-needle", required=True)
    ap.add_argument("--recipient", required=True)
    ap.add_argument("--needle", required=True)
    args = ap.parse_args()

    sender_j = journal(args.sender)
    recipient_j = journal(args.recipient)
    sends = prompt_at(sender_j, args.sender_needle)
    blocks = user_blocks(recipient_j, args.needle)

    print(f"отправок с якорём отправителя: {len(sends)}")
    for line_no, stamp, prompt in sends:
        pb = prompt.encode("utf-8")
        print(f"  line {line_no}  {stamp}  prompt {len(pb)} Б / {len(prompt)} зн.")
    print(f"блоков получателя с якорем: {len(blocks)}")
    for stamp, text in blocks:
        raw = text.encode("utf-8")
        best = None
        for _line_no, _stamp, prompt in sends:
            pb = prompt.encode("utf-8")
            if pb in raw:
                best = pb
                break
        print(
            f"  {stamp} | блок {len(raw)} Б / {len(text)} зн. | prompt внутри побайтово: {best is not None}"
            f" | надбавка от prompt: {len(raw) - len(best) if best else 'н/д'} Б"
        )


if __name__ == "__main__":
    main()
