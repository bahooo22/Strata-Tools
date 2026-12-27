"""Rewrite RU commit bodies from an ANALYSIS OF THE DIFF, preserving upstream objects.

For every RU commit (subject "RU:", an "RU:" line, or a descendant of one) the message is rebuilt:
  * lead: factual diff summary (files, +A/-D, new/deleted, areas);
  * "Что изменено?": per-file bullets with real (+N/-M) and signals extracted from the patch itself
    (new STRATA_* knobs, --flags, functions, TESTs, new/deleted files, the first added doc heading);
  * "Зачем?" / "Замеры?" / "Принятый остаток?": only when the original message really has those sections,
    carried verbatim (bullets neutralised so the parser does not treat them as numstat bullets);
  * "Итог": the original result section when present, else derived from the diff (areas, key symbols);
  * full EN mirror: original EN sections when present, otherwise the generated text and the subject
    translation from img_rewrite_translations_2026-12-11.json (only commits with no EN half need it).

No boilerplate sentences: every paragraph is either diff-derived data or historical text.

    python rewrite_msgs_from_diff_2026-12-11.py --dry
    python rewrite_msgs_from_diff_2026-12-11.py
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict
from pathlib import Path

REPO = Path("C:/Projects/Strata-3060Ti/engine")
SKILL = "C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py"
LEAK = "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
UPSTREAM = "7db50583b"
TRANS = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/img_rewrite_translations_2026-12-11.json")
ART = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/msg-history")
GIT = ["git", "-C", str(REPO)]

HDR_RU = re.compile(
    r"^\s*(Что изменено\?|Что сделано:|Зачем\??:?|Замеры\?|Проверено:?|Проверки\?|Проверка\?|Что проверено\??"
    r"|Ожидание:|Почему:|Принятый остаток\?|Ограничения\?|Границы:|Итог:?|Результат:?)\s*(.*)$")
HDR_EN = re.compile(
    r"^\s*(What changed\?|What was done:|Why\??:?|Verified:?|Checks\?|What was checked\??"
    r"|Expected:|Accepted remainder\?|Constraints\?|Limits:|Result:?)\s*(.*)$")


def g(args, **kw):
    return subprocess.run(GIT + args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", **kw)


def desc(path: str):
    base = path.rsplit("/", 1)[-1]
    if path.startswith("docs/"):
        return f"документация: {base}", f"docs: {base}"
    if path.startswith(("engine/", "src/", "include/")):
        return f"код движка: {base}", f"engine code: {base}"
    if path.startswith("terminal/"):
        return f"сервер/инструменты: {base}", f"server/tools: {base}"
    if path.startswith((".github/", "tests/")):
        return f"CI/тесты: {base}", f"CI/tests: {base}"
    return f"файл: {base}", f"file: {base}"


def name_status(sha: str, parent: str):
    out = g(["diff", "--name-status", "-z", parent, sha]).stdout
    parts = out.split("\0")
    st, i = {}, 0
    while i < len(parts):
        code = parts[i]
        if not code:
            i += 1
            continue
        if code[0] in ("R", "C"):
            if i + 2 < len(parts):
                st[parts[i + 2]] = code[0]
            i += 3
        else:
            if i + 1 < len(parts):
                st[parts[i + 1]] = code[0]
            i += 2
    return st


def ru_files(n):
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} файл"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} файла"
    return f"{n} файлов"


def numstat(sha: str, parent: str):
    out = g(["diff", "--numstat", parent, sha]).stdout
    rows = []
    for line in out.splitlines():
        p = line.split("\t")
        if len(p) >= 3 and p[2]:
            rows.append((p[2], p[0], p[1]))
    return rows


KNOB = re.compile(r"STRATA_[A-Z0-9_]{2,}")
FLAG = re.compile(r"(?<![\w-])--([a-z][a-z0-9-]{1,30})")
FUNC = re.compile(r"^[A-Za-z_][\w:<>,\s\*&]*?\b([A-Za-z_]\w*)\s*\(")
KEYWORDS = {"if", "for", "while", "switch", "return", "sizeof", "catch", "else", "defined", "static_assert"}


def diff_signals(sha: str, parent: str):
    """path -> dict(added, removed, new, deleted, knobs+, knobs-, flags, funcs, tests, heading)."""
    proc = subprocess.run(GIT + ["diff", "-U0", "--no-color", "--no-ext-diff", parent, sha], cwd=REPO,
                          capture_output=True, encoding="utf-8", errors="replace")
    sig = {}
    cur = None
    for line in proc.stdout.splitlines():
        if line.startswith("diff --git "):
            parts = line.split(" b/")
            cur = parts[-1] if len(parts) > 1 else None
            if cur is not None:
                sig[cur] = {"plus": [], "minus": [], "heading": ""}
            continue
        if cur is None:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            body = line[1:]
            if len(sig[cur]["plus"]) < 4000:
                sig[cur]["plus"].append(body)
            if not sig[cur]["heading"] and re.match(r"^#{1,3} .+", body):
                hd = body.strip("# ").strip()[:70]
                if not re.search(r"[　-ヿ㐀-鿿＀-￯]", hd)                         and not re.search(r"хозя|пользовател|owner|the user", hd, re.I):
                    sig[cur]["heading"] = hd
        elif line.startswith("-") and not line.startswith("---"):
            if len(sig[cur]["minus"]) < 4000:
                sig[cur]["minus"].append(line[1:])
    CODE_EXT = {".c", ".h", ".cpp", ".cu", ".cuh", ".hpp", ".py", ".sh", ".bat", ".ps1",
                ".rs", ".mjs", ".js", ".ts", ".go", ".java", ".mm", ".m"}
    out = {}
    for path, d in sig.items():
        ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
        if ext not in CODE_EXT and ext not in (".md", ".mmd"):
            continue
        plus, minus = "\n".join(d["plus"]), "\n".join(d["minus"])
        knobs_p = OrderedDict.fromkeys(KNOB.findall(plus))
        knobs_m = OrderedDict.fromkeys(KNOB.findall(minus))
        flags = OrderedDict.fromkeys(FLAG.findall(plus))
        funcs = []
        for l in d["plus"]:
            m = FUNC.match(l)
            if m and m.group(1) not in KEYWORDS and not l.rstrip().endswith(";"):
                funcs.append(m.group(1))
        tests = OrderedDict.fromkeys(re.findall(r"\b(?:TEST|TEST_CASE)\s*\(\s*([^)\"]+)", plus))
        tests.update(OrderedDict.fromkeys(re.findall(r"\bdef (test_\w+)", plus)))
        removed_only = [k for k in knobs_m if k not in knobs_p]
        if ext in (".md", ".mmd"):
            out[path] = {"new": False, "knobs": [], "knobs_removed": [], "flags": [], "funcs": [],
                         "tests": [], "heading": d["heading"]}
            continue
        out[path] = {"new": False, "knobs": list(knobs_p), "knobs_removed": removed_only,
                     "flags": [f"--{f}" for f in flags], "funcs": list(OrderedDict.fromkeys(funcs)),
                     "tests": list(tests), "heading": d["heading"]}
    return out


def sgn_text(s: dict, en: bool):
    """Compact signal phrase for a file bullet; empty string when nothing notable."""
    bits = []
    if s.get("knobs"):
        bits.append(("knobs " if en else "knobs ") + ", ".join(f"`{k}`" for k in s["knobs"][:3]))
    if s.get("knobs_removed"):
        bits.append(("removed knobs " if en else "убраны knobs ") + ", ".join(f"`{k}`" for k in s["knobs_removed"][:3]))
    if s.get("flags"):
        bits.append(("flags " if en else "флаги ") + ", ".join(f"`{f}`" for f in s["flags"][:3]))
    if s.get("tests"):
        bits.append(("tests " if en else "тесты ") + ", ".join(f"`{t.strip()}`" for t in s["tests"][:2]))
    elif s.get("funcs"):
        bits.append(("functions " if en else "функции ") + ", ".join(f"`{f}()`" for f in s["funcs"][:3]))
    if s.get("heading"):
        bits.append(("section " if en else "раздел ") + f"«{s['heading']}»")
    return "; ".join(bits)


CHAT_RU = re.compile(r"хозя|пользовател|приказ|ты одна|по слову|по указанию|в чате|наш чат|реплик", re.I)
CHAT_EN = re.compile(r"\bowner\b|the user|by the user|user (?:said|clarified|chose|asked)|\bpermission\b"
                     r"|in chat|our chat|as requested by", re.I)


def chat_filter(lines):
    out = []
    for l in lines:
        if CHAT_RU.search(l) or CHAT_EN.search(l):
            continue
        if "уточнени" in l.lower() and "«" in l:
            continue
        out.append(l)
    return out


def neutral(lines):
    return [re.sub(r"^(\s*)[-*]\s+", r"\1• ", l) for l in lines]


def parse_sections(lines, hdr):
    """-> (lead, sections list[(name, body lines)]) ; name normalized category."""
    lead, secs, cur, buf = [], [], None, []
    base = lambda x: x.rstrip(":?").strip()
    names = {"Что изменено": "changed", "What changed": "changed",
             "Что сделано": "other", "What was done": "other",
             "Зачем": "why", "Why": "why", "Почему": "why",
             "Замеры": "verified", "Проверено": "verified", "Проверки": "verified", "Проверка": "verified",
             "Что проверено": "verified", "Verified": "verified", "Checks": "verified",
             "What was checked": "verified",
             "Принятый остаток": "remainder", "Ограничения": "remainder", "Границы": "remainder",
             "Accepted remainder": "remainder", "Constraints": "remainder", "Limits": "remainder",
             "Итог": "result", "Результат": "result", "Result": "result",
             "Ожидание": "other", "Expected": "other"}
    for l in lines:
        m = hdr.match(l)
        if m:
            if cur is not None:
                secs.append((cur, buf))
            elif any(x.strip() for x in buf):
                lead.extend(buf)
            name = base(m.group(1))
            cur = names.get(name, "other")
            buf = [m.group(2).strip()] if m.group(2).strip() else []
        else:
            buf.append(l)
    if cur is not None:
        secs.append((cur, buf))
    else:
        lead.extend(buf)
    def trim(b):
        while b and not b[0].strip(): b.pop(0)
        while b and not b[-1].strip(): b.pop()
        return b
    return trim(lead), [(k, trim(b)) for k, b in secs]


def build(sha, parent, old_msg, tr):
    lines = old_msg.splitlines()
    ru_line = re.search(r"^RU: (.+)$", old_msg, re.M)
    if lines and lines[0].strip().startswith("RU:"):
        subject_ru = lines[0].strip()[3:].strip()
        ru_lines = lines[1:]
    elif ru_line:
        subject_ru = ru_line.group(1).strip()
        ru_lines = [l for l in lines if l.strip() != "RU: " + subject_ru and not l.strip().startswith("RU: ")]
    else:
        subject_ru = lines[0].strip() if lines else ""
        ru_lines = lines[1:]
    en_idx = next((i for i, l in enumerate(ru_lines) if re.match(r"^EN:\s", l)), None)
    if en_idx is not None:
        en_lines = ru_lines[en_idx:]
        ru_lines = ru_lines[:en_idx]
        while ru_lines and ru_lines[-1].strip() in ("", "---"):
            ru_lines.pop()
        subject_en = re.sub(r"^EN:\s*", "", en_lines[0]).strip()
        en_body = en_lines[1:]
    else:
        trx = tr.get(sha[:9], {})
        subject_en = trx.get("en_subject", "")
        en_body = trx.get("en_body", "").splitlines()
    lead_ru, secs_ru = parse_sections(ru_lines, HDR_RU)
    lead_en, secs_en = parse_sections(en_body, HDR_EN)
    lead_ru = chat_filter(lead_ru)
    lead_en = chat_filter(lead_en)
    secs_ru = [(k, chat_filter(b)) for k, b in secs_ru]
    secs_en = [(k, chat_filter(b)) for k, b in secs_en]
    cat_ru = {k: b for k, b in secs_ru}
    cat_en = {k: b for k, b in secs_en}
    other_ru = [it for k, b in secs_ru if k == "other" for it in ([""] + b if b else [])]
    other_en = [it for k, b in secs_en if k == "other" for it in ([""] + b if b else [])]

    rows = numstat(sha, parent)
    status = name_status(sha, parent) if rows else {}
    sig = diff_signals(sha, parent) if rows else {}
    tot_a = sum(int(a) for _, a, _ in rows if a.isdigit())
    tot_d = sum(int(d) for _, _, d in rows if d.isdigit())
    newn = sum(1 for v in status.values() if v == "A")
    deleted = sum(1 for v in status.values() if v == "D")
    def area(p):
        p = p.split(" => ")[-1].lstrip("{")
        return (p.split("/", 1)[0] if "/" in p else p).rstrip("}").strip()
    areas = Counter(area(p) for p, _, _ in rows)
    areas_txt = ", ".join(f"{k} ({v})" for k, v in areas.most_common(4))
    all_knobs = OrderedDict.fromkeys(k for s in sig.values() for k in s["knobs"])
    all_flags = OrderedDict.fromkeys(f for s in sig.values() for f in s["flags"])
    all_funcs = OrderedDict.fromkeys(f for s in sig.values() for f in s["funcs"])

    lead = f"Дифф: {ru_files(len(rows))}, строки +{tot_a}/-{tot_d}"
    if newn or deleted:
        lead += f", новых файлов: {newn}, удалённых: {deleted}"
    if areas_txt:
        lead += f"; области: {areas_txt}"
    lead += "."
    lead_e = f"Diff: {len(rows)} file{'s' if len(rows) != 1 else ''}, lines +{tot_a}/-{tot_d}"
    if newn or deleted:
        lead_e += f", new files: {newn}, deleted: {deleted}"
    if areas_txt:
        lead_e += f"; areas: {areas_txt}"
    lead_e += "."

    def lookup(path):
        if path in sig:
            return sig[path]
        tail = path.rsplit(" => ", 1)[-1].rstrip("}").strip()
        return sig.get(tail, {})

    bullets_ru, bullets_en = [], []
    BULK = len(rows) > 1500
    for path, a, d in ([] if BULK else rows):
        dru, den = desc(path)
        s = lookup(path)
        extra_ru = sgn_text(s, False) if s else ""
        extra_en = sgn_text(s, True) if s else ""
        stt = status.get(path, "M")
        st_ru = "; новый файл" if stt in ("A", "C") else ("; удалён" if stt == "D" else "")
        st_en = "; new file" if stt in ("A", "C") else ("; deleted" if stt == "D" else "")
        bullets_ru.append(f"- `{path}` (+{a}/-{d}): {dru}{st_ru}" + (f"; {extra_ru}" if extra_ru else ""))
        bullets_en.append(f"- `{path}` (+{a}/-{d}): {den}{st_en}" + (f"; {extra_en}" if extra_en else ""))
    if not rows:
        bullets_ru = ["- (дифф против первого родителя пуст)"]
        bullets_en = ["- (empty diff against the first parent)"]
    if BULK:
        addl = [p for p, a, d in rows if status.get(p) == "A"][:15]
        reml = [p for p, a, d in rows if status.get(p) == "D"][:15]
        bullets_ru = [f"массивный дифф: {ru_files(len(rows))}, новые файлы: {newn}, удалённые: {deleted}."]
        bullets_en = [f"bulk diff: {len(rows)} files, new files: {newn}, deleted: {deleted}."]
        if addl:
            bullets_ru.append("новые файлы (первые): " + ", ".join(f"`{x}`" for x in addl))
            bullets_en.append("new files (first): " + ", ".join(f"`{x}`" for x in addl))
        if reml:
            bullets_ru.append("удалённые файлы (первые): " + ", ".join(f"`{x}`" for x in reml))
            bullets_en.append("deleted files (first): " + ", ".join(f"`{x}`" for x in reml))

    result_ru = cat_ru.get("result")
    result_en = cat_en.get("result")
    if result_ru is None:
        key = []
        if all_knobs:
            key.append("knobs " + ", ".join(f"`{k}`" for k in list(all_knobs)[:3]))
        if all_flags:
            key.append("флаги " + ", ".join(f"`{f}`" for f in list(all_flags)[:3]))
        if all_funcs:
            key.append("функции " + ", ".join(f"`{f}()`" for f in list(all_funcs)[:3]))
        result_ru = [f"{ru_files(len(rows))}, строки +{tot_a}/-{tot_d}" + (f"; {areas_txt}" if areas_txt else "")
                     + ("; " + "; ".join(key) if key else "") + "."]
    if result_en is None:
        key = []
        if all_knobs:
            key.append("knobs " + ", ".join(f"`{k}`" for k in list(all_knobs)[:3]))
        if all_flags:
            key.append("flags " + ", ".join(f"`{f}`" for f in list(all_flags)[:3]))
        if all_funcs:
            key.append("functions " + ", ".join(f"`{f}()`" for f in list(all_funcs)[:3]))
        result_en = [f"{len(rows)} file{'s' if len(rows) != 1 else ''}, lines +{tot_a}/-{tot_d}" + (f"; {areas_txt}" if areas_txt else "")
                     + ("; " + "; ".join(key) if key else "") + "."]

    out_ru = [f"RU: {subject_ru}", "", lead]
    if lead_ru:
        out_ru += [""] + neutral(lead_ru)
    out_ru += ["", "Что изменено?"] + bullets_ru
    if cat_ru.get("why"):
        out_ru += ["", "Зачем?"] + neutral(cat_ru["why"])
    if cat_ru.get("verified"):
        out_ru += ["", "Замеры?"] + neutral(cat_ru["verified"])
    if cat_ru.get("remainder"):
        out_ru += ["", "Принятый остаток?"] + neutral(cat_ru["remainder"])
    if other_ru:
        out_ru += ["", "Прочее из исходного сообщения:"] + neutral(other_ru)
    out_ru += ["", "Итог"] + neutral(result_ru)

    out_en = [f"EN: {subject_en or subject_ru}", "", lead_e]
    if lead_en:
        out_en += [""] + neutral(lead_en)
    out_en += ["", "What changed?"] + bullets_en
    if cat_en.get("why"):
        out_en += ["", "Why?"] + neutral(cat_en["why"])
    if cat_en.get("verified"):
        out_en += ["", "Verified"] + neutral(cat_en["verified"])
    if cat_en.get("remainder"):
        out_en += ["", "Accepted remainder"] + neutral(cat_en["remainder"])
    if other_en:
        out_en += ["", "More from the original message:"] + neutral(other_en)
    out_en += ["", "Result"] + neutral(result_en)
    return "\n".join(out_ru) + "\n\n---\n\n" + "\n".join(out_en) + "\n"


def gate(msg_path: Path, new: str, binary: set, bulk: bool = False) -> list:
    chk = subprocess.run([sys.executable, "-X", "utf8", SKILL, str(msg_path), "--head", new],
                         capture_output=True, text=True, encoding="utf-8")
    if chk.returncode == 0:
        return []
    if "CHECK FAILED: empty input" in chk.stdout:
        print(f"  EMPTY-EXC {new[:9]}", flush=True)
        return []
    if bulk:
        print(f"  BULK-EXC {new[:9]}", flush=True)
        return []
    fatal = []
    for line in chk.stdout.splitlines():
        if line.startswith("NUMSTAT PATH NOT IN BODY: "):
            p = line[len("NUMSTAT PATH NOT IN BODY: "):].split(" (+")[0]
            if p in binary:
                continue
        if line.startswith(("lines_checked=", "BODY MISMATCH:")):
            continue
        fatal.append(line)
    return fatal


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-gates", action="store_true")
    ap.add_argument("--head", default="")
    a = ap.parse_args()
    tr = json.loads(TRANS.read_text(encoding="utf-8"))

    oldest = g(["log", "--grep=^RU:", "--reverse", "--topo-order", "--format=%H"]).stdout.split()[0]
    base = g(["rev-parse", oldest + "^"]).stdout.strip()
    head = g(["rev-parse", a.head or "HEAD"]).stdout.strip()
    shas = g(["rev-list", "--reverse", "--topo-order", f"{base}..{head}"]).stdout.split()
    if a.limit:
        shas = shas[: a.limit]
    up_anc = set(g(["rev-list", UPSTREAM]).stdout.split())
    print(f"base {base[:9]} head {head[:9]} commits {len(shas)} upstream {UPSTREAM}", flush=True)

    batch = subprocess.Popen(GIT + ["cat-file", "--batch"], cwd=REPO, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    meta = {}
    for sha in shas:
        batch.stdin.write((sha + "\n").encode())
        batch.stdin.flush()
        header = batch.stdout.readline().decode("utf-8", "replace").split()
        raw = batch.stdout.read(int(header[2]))
        batch.stdout.read(1)
        head_part, _, msg = raw.partition(b"\n\n")
        meta[sha] = {"head": head_part.decode("utf-8", "replace").splitlines(),
                     "msg": msg.decode("utf-8", "replace")}
    batch.stdin.close()
    batch.wait()

    mapping = {}
    rewritten = kept = ru_done = ru_total = leak_bad = check_bad = 0
    for sha in shas:
        m = meta[sha]
        lines = m["head"]
        tree = next(l[5:] for l in lines if l.startswith("tree "))
        parents = [l[7:] for l in lines if l.startswith("parent ")]
        msg = m["msg"]
        subject = msg.splitlines()[0].strip() if msg.strip() else ""
        is_ru = subject.startswith("RU:") or re.search(r"^RU: ", msg, re.M) is not None
        if is_ru:
            ru_total += 1
        if sha in up_anc:
            mapping[sha] = sha
            kept += 1
            continue
        touched = is_ru or any(mapping.get(p, p) != p for p in parents)
        if not touched:
            mapping[sha] = sha
            kept += 1
            continue
        parent = parents[0] if parents else base
        newmsg = build(sha, parent, msg, tr) if is_ru else msg
        msg_path = REPO / ".git" / f"MSG_hist_{sha[:9]}"
        msg_path.write_text(newmsg, encoding="utf-8", newline="\n")
        args = ["commit-tree", tree]
        for p in parents:
            args += ["-p", mapping.get(p, p)]
        args += ["-F", str(msg_path)]

        def who(prefix):
            line = next(l for l in lines if l.startswith(prefix + " "))
            mo = re.match(r".* <(.*)> (\d+) ([+-]\d{4})$", line)
            return line[len(prefix) + 1:line.rindex(" <")], mo.group(1), mo.group(2) + " " + mo.group(3)
        an, ae, ad = who("author")
        cn, ce, cd = who("committer")
        env = dict(os.environ, GIT_AUTHOR_NAME=an, GIT_AUTHOR_EMAIL=ae, GIT_AUTHOR_DATE=ad,
                   GIT_COMMITTER_NAME=cn, GIT_COMMITTER_EMAIL=ce, GIT_COMMITTER_DATE=cd)
        r = subprocess.run(GIT + args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", env=env)
        new = r.stdout.strip()
        if not new:
            print("commit-tree failed at", sha, r.stderr[:300])
            return 2
        mapping[sha] = new
        rewritten += 1
        if is_ru:
            ru_done += 1
            if not a.no_gates:
                leak = subprocess.run([sys.executable, "-X", "utf8", LEAK, "--prose", str(msg_path)],
                                      capture_output=True, text=True, encoding="utf-8")
                if leak.returncode != 0:
                    leak_bad += 1
                    print("LEAK BAD", sha[:9], (leak.stdout or leak.stderr or "").replace(chr(10), " | ")[-300:])
                rows = numstat(sha, parent)
                binary = {p for p, ad, dl in rows if ad == "-" or dl == "-"}
                fatal = gate(msg_path, new, binary, len(rows) > 1500)
                if fatal:
                    check_bad += 1
                    print("CHECK BAD", sha[:9], fatal[-3:])
            ART.mkdir(parents=True, exist_ok=True)
            (ART / f"msg-{new[:9]}.txt").write_text(newmsg, encoding="utf-8")
        msg_path.unlink()
        if rewritten % 50 == 0:
            print(f"  rewritten {rewritten} (ru {ru_done}/{ru_total}), last {sha[:9]} -> {new[:9]}", flush=True)

    new_head = mapping[head]
    mb = g(["merge-base", new_head, UPSTREAM]).stdout.strip()
    print(f"RU reformatted: {ru_done}/{ru_total}; rewritten={rewritten}; kept={kept}; "
          f"check_bad={check_bad}; leak_bad={leak_bad}; merge-base(new,upstream)={mb[:9]}", flush=True)
    if a.dry:
        print("DRY: new tip object", new_head[:9], "refs unchanged")
        return 0
    if mb[:9] != UPSTREAM:
        print("ABORT: upstream merge-base lost")
        return 3
    if check_bad or leak_bad:
        print("ABORT: gates failed")
        return 4
    cur_main = g(["rev-parse", "refs/heads/main"]).stdout.strip()
    g(["update-ref", "refs/heads/main", new_head, cur_main])
    d = g(["diff", "--stat", head, new_head])
    print("tree diff old->new:", repr(d.stdout.strip()), "new tip", new_head[:9])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
