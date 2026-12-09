"""Локализация расхождений между доставленным prompt и файлом письма.

Авторитетная мерка дословности - `sent_prompt_restore.py` (--check/--apply): она сверяет носитель
с доставкой и умеет приводить архив. Эта скрипт добавляет только ГДЕ и В ЧЁМ: группы строк,
классы символов склеенного токена. Нужна после n_sends_audit.py: канон говорит «DIFFERENT» и
печатает первый отличающийся байт, а здесь видно, где именно и в чём (склейка алфавитов,
потерянный LF, иное слово). Склейки кириллицы с латиницей маскируются классами символов - живые
токены не печатаются, чтобы артефакт сам не стал носителем протечки.

Запуск:
    python n_verbatim_diff.py --marker TEXT --compare-file PATH [--jsonl PATH]
"""
import argparse
import difflib
import glob
import json
import os
import pathlib
import re
import sys
import unicodedata

sys.stdout.reconfigure(encoding="utf-8")

DEFAULT_DIR = r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Strata-3060Ti"
SEND_TOOL = "mcp__builtin__send_message_to_chat_session"
WORD = re.compile(r"[^\W\d_]+")


def cls(ch):
    o = ord(ch)
    if 0x410 <= o <= 0x44F or o in (0x401, 0x451):
        return "кир"
    return "лат" if "LATIN" in unicodedata.name(ch, "") else "проч"


def pattern(word):
    out, cur, n = [], None, 0
    for ch in word:
        c = cls(ch)
        if c == cur:
            n += 1
        else:
            if cur:
                out.append("%s%d" % (cur, n))
            cur, n = c, 1
    out.append("%s%d" % (cur, n))
    return "+".join(out)


def glued(word):
    p = pattern(word)
    return "кир" in p and "лат" in p


def sanitize(line):
    return WORD.sub(lambda m: "<склеен:%s>" % pattern(m.group(0)) if glued(m.group(0)) else m.group(0), line)


def word_span(text, pos):
    a = pos
    while a > 0 and (text[a - 1].isalpha() or text[a - 1] == "_"):
        a -= 1
    b = pos
    while b < len(text) and (text[b].isalpha() or text[b] == "_"):
        b += 1
    return a, b


def collect(path, marker):
    hits = []
    with open(path, "rb") as handle:
        for line_no, raw in enumerate(handle, 1):
            try:
                record = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                continue
            for block in (record.get("message") or {}).get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") != "tool_use" or block.get("name") != "mcp_call":
                    continue
                inp = block.get("input") or {}
                if inp.get("toolName") != SEND_TOOL:
                    continue
                args = inp.get("arguments")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except Exception:
                        args = {}  # журнал чужого сеанса: аргумент может быть усечён при записи
                args = args if isinstance(args, dict) else {}
                prompt = args.get("prompt") or ""
                if marker in prompt:
                    hits.append((line_no, record.get("timestamp"), prompt))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jsonl", default=None)
    ap.add_argument("--marker", required=True)
    ap.add_argument("--compare-file", required=True)
    ap.add_argument("--pick", type=int, default=-1, help="индекс хита, -1 - последний")
    args = ap.parse_args()
    fb = pathlib.Path(args.compare_file).read_bytes()
    # По умолчанию перебираем ВСЕ журналы каталога: mtime-выбор одного файла (как в
    # n_sends_audit.py) лжёт, когда параллельный сеанс пишется свежее моего.
    paths = [args.jsonl] if args.jsonl else sorted(glob.glob(os.path.join(DEFAULT_DIR, "*.jsonl")))
    hits = []
    for path in paths:
        for line_no, ts, prompt in collect(path, args.marker):
            hits.append((os.path.basename(path), line_no, ts, prompt))
    print("просканировано журналов:", len(paths))
    print("хитов по маркеру:", len(hits))
    if not hits:
        print("ХИТ НЕ НАЙДЕН")
        return 1
    src, line, ts, prompt = hits[args.pick]
    pb = prompt.encode("utf-8")
    print("журнал хита:", src)
    print("строка журнала prompt:", line, "| метка", ts)
    print("prompt", len(pb), "байт /", len(prompt), "знаков | файл", len(fb), "байт /",
          len(fb.decode("utf-8")), "знаков")
    print("равны побайтово:", pb == fb, "| расхождение по байтам:", len(pb) - len(fb))
    ps, fs = prompt.splitlines(), fb.decode("utf-8").splitlines()
    print("строк: prompt", len(ps), "| файл", len(fs))
    groups = 0
    pair = None
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=fs, b=ps, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        groups += 1
        if tag == "replace" and i2 - i1 == 1 and j2 - j1 == 1 and pair is None:
            pair = (fs[i1], ps[j1], i1 + 1)
        print("--- %s  файл:%d-%d  prompt:%d-%d" % (tag, i1 + 1, i2, j1 + 1, j2))
        for x in fs[i1:i2]:
            print("  ФАЙЛ  :", sanitize(x)[:170])
        for x in ps[j1:j2]:
            print("  PROMPT:", sanitize(x)[:170])
    print("групп расхождений по строкам:", groups)
    diff_at = next((i for i in range(min(len(pb), len(fb))) if pb[i] != fb[i]), -1)
    print("первый отличающийся байт:", diff_at)
    if pair:
        f_line, p_line, f_no = pair
        c = next((i for i in range(min(len(f_line), len(p_line))) if f_line[i] != p_line[i]),
                 min(len(f_line), len(p_line)))
        for label, text in (("файл", f_line), ("prompt", p_line)):
            a, b = word_span(text, c)
            w = text[a:b]
            print("токен в %s : строка %d, позиция %d-%d / %d зн. / классы %s / склейка %s"
                  % (label, f_no, a, b, len(w), pattern(w), "да" if glued(w) else "нет"))
    print("хвост файла :", repr(fb[-24:].decode("utf-8", "replace")))
    print("хвост prompt:", repr(pb[-24:].decode("utf-8", "replace")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
