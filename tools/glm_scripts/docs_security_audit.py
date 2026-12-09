"""Audit of docs/scripts and docs/archive: secret patterns, broken relative links, foreign projects.

Prints only masked values (first 4 chars + length), never a token body.
Usage:
    python docs_security_audit.py --root <docs dir> [--json-out <file>]
    python docs_security_audit.py --selftest
"""

import argparse
import collections
import json
import os
import re
import sys
import tempfile

PATTERNS = [
    ("ghp_", re.compile(r"ghp_[A-Za-z0-9_]{4,}")),
    ("github_pat_", re.compile(r"github_pat_[A-Za-z0-9_]{4,}")),
    ("sk-", re.compile(r"\bsk-[A-Za-z0-9_-]{4,}")),
    ("AKIA", re.compile(r"\bAKIA[0-9A-Z]{4,}")),
    ("Bearer ", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{4,}")),
    # also the env-style spelling: GH_TOKEN=..., GITHUB_TOKEN: ...
    ("token=", re.compile(r"\b[A-Za-z0-9_]*token\w*\s*[=:]\s*[^\s\"']{4,}", re.I)),
    ("api_key", re.compile(r"\bapi[_-]key\b[^\n]{0,60}", re.I)),
    ("password", re.compile(r"\bpassw(?:or)?d\b[^\n]{0,60}", re.I)),
    ("passwd", re.compile(r"\bpasswd\b[^\n]{0,60}", re.I)),
    ("secret", re.compile(r"\bsecret\b[^\n]{0,60}", re.I)),
    ("Authorization:", re.compile(r"\bAuthorization\b[^\n]{0,60}", re.I)),
    # a token built at runtime from a quoted prefix plus generated characters ("ghp_" + ("A"*36))
    ("split-concat", re.compile(r"[\"'](ghp_|github_pat_|sk-|AKIA|Bearer|token)[_\-]?\s*[\"']\s*[+]")),
    # outside the requested list, but the usual shapes of a real credential
    ("extra-shape", re.compile(r"\b(AIza[0-9A-Za-z_-]{4,}|xox[baprs]-[0-9A-Za-z-]{4,}|[a-z]{2,6}_live_[0-9A-Za-z-]{4,}|eyJ[0-9A-Za-z_.=-]{16,}|[0-9a-f]{24,})")),
]

# a value pulled from the environment / a credential helper / a prompt is not a leaked literal
INDIRECT = re.compile(
    r"environ|getenv|credential\s+fill|keyring|\.netrc|netrc|\binput\s*\(|getsecret|"
    r"read_key|token_file|--token-file|secretstore|SecretStore|clipaste|from\s+clipboard",
    re.I,
)
PLACEHOLDER = re.compile(
    r"^(?:x{3,}|<[^>]+>|\$[{(]?|%[A-Z_]+%|REPLACE\w*|YOUR\w*|changeme|redacted|masked|"
    r"dummy|example|sample|placeholder|none|null|todo|<>)",
    re.I,
)
# a detector for credentials is not a credential itself: re.compile(r"sk-..."), SIGS = ["sk-ant-..."]
SIGNATURE = re.compile(r"re\.compile|startswith|SIGS|SIGNATURE|PATTERN|leakcheck|scan_for", re.I)
# context that says "this hex blob is a commit id", not "this is a secret"
GITISH = re.compile(
    r"commit|коммит|\bsha\b|sha-?1|\bgit\b|rev\b|HEAD|merge-base|blob|tree\b|parent|author|"
    r"rebuild|hash-object|update-ref|refs/|\bh[ée]?sh|хеш|hash|branch|tag\b",
    re.I,
)
TRAILING = "\"'`,;)]}>\\ \t"
# secrets.GITHUB_TOKEN / process.env.FOO / os.environ["X"] -- a name of a credential, not its body
REF_SHAPE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\s*$")


def value_of(pattern_name, text, match):
    """Return the token-shaped part of a hit, or '' when the hit is only a keyword."""
    if pattern_name == "split-concat":
        return match.group(1)
    if pattern_name == "extra-shape":
        return match.group(1)
    span = match.group(0)
    if pattern_name in ("ghp_", "github_pat_", "AKIA"):
        return span
    if pattern_name == "sk-":
        return span
    m = re.search(r"[=:]\s*([^\s]+)", span)
    if m:
        return m.group(1).strip(TRAILING)
    parts = span.split()
    return parts[-1] if len(parts) > 1 else ""


def mask(value):
    head = value[:4]
    return head + "…(len=%d)" % len(value)


def scrub(line):
    """Every pattern match in the printed context is replaced, so no token body can travel."""
    out = line
    for _name, rx in PATTERNS:
        out = rx.sub(lambda m: "<masked>", out)
    return out


def classify(pattern_name, line, value):
    if SIGNATURE.search(line):
        return "signature"
    if pattern_name == "split-concat":
        # "Bearer "/"token " glued to a variable is a header built at runtime, not a key split in two;
        # only a credential signature (ghp_, sk-, AKIA) concatenated with body text is a real literal.
        return "header" if value.lower() in ("bearer", "token") else "split"
    if not value:
        return "keyword"
    if INDIRECT.search(line):
        return "indirect"
    if PLACEHOLDER.match(value):
        return "placeholder"
    if REF_SHAPE.match(value) or "{" in value or "(" in value or "$" in value:
        return "reference"
    if pattern_name in ("ghp_", "github_pat_", "sk-", "AKIA") or len(value) >= 12:
        # a bare hex blob is a git object id far more often than a credential
        if re.fullmatch(r"[0-9a-f]{24,64}", value) and GITISH.search(line):
            return "hash"
        return "literal"
    return "keyword"


def scan_tree(root, sub):
    hits = []
    files = []
    scripts_dir = os.path.join(root, sub)
    for dirpath, _dirnames, names in os.walk(scripts_dir):
        for name in sorted(names):
            files.append(os.path.join(dirpath, name))
    for path in sorted(files):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
        except OSError:
            continue
        rel = os.path.relpath(path, root).replace("\\", "/")
        for no, line in enumerate(lines, 1):
            for name, rx in PATTERNS:
                for m in rx.finditer(line):
                    value = value_of(name, line, m)
                    hits.append(
                        {
                            "file": rel,
                            "line": no,
                            "area": sub,
                            "pattern": name,
                            "kind": classify(name, line, value),
                            "mask": mask(value) if value else "",
                            "context": re.sub(r"\s+", " ", scrub(line).strip())[:140],
                        }
                    )
    return files, hits


LINK = re.compile(r"(?<![\w)\]])(!?)\[([^\]]*)\]\(([^)\s]+)")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
# not a link: a path shortened with an ellipsis in the text, or a placeholder word
PSEUDO = re.compile("…" + r"|^(?:url|path|link|href|link_text)$")


def scan_links(root):
    archive = os.path.join(root, "archive")
    total = 0
    images = 0
    broken = []
    absolute = []
    pseudo = []
    md_files = []
    for dirpath, _dirnames, names in os.walk(archive):
        for name in sorted(names):
            if name.lower().endswith(".md"):
                md_files.append(os.path.join(dirpath, name))
    for path in sorted(md_files):
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        rel = os.path.relpath(path, root).replace("\\", "/")
        for m in LINK.finditer(text):
            is_image, _label, url = m.group(1), m.group(2), m.group(3)
            total += 1
            if is_image:
                images += 1
            if SCHEME.match(url):
                absolute.append((rel, url))
                if url.lower().startswith("file:"):
                    target = url[5:].split("#", 1)[0]
                    if target.startswith("///"):
                        target = target[3:]
                    target = target.replace("%20", " ")
                    if not os.path.exists(target):
                        broken.append(
                            {"file": rel, "url": url, "resolves_to": target, "kind_link": "file"}
                        )
                continue
            if PSEUDO.match(url):
                pseudo.append((rel, url))
                continue
            clean = url.split("#", 1)[0].split("?", 1)[0]
            clean = clean.replace("%20", " ").replace("%25", "%")
            if not clean:
                continue
            target = os.path.normpath(os.path.join(os.path.dirname(path), clean))
            if not os.path.exists(target):
                broken.append(
                    {"file": rel, "url": url, "resolves_to": target.replace("\\", "/"), "kind_link": "rel"}
                )
    return md_files, total, images, broken, absolute, pseudo


FOREIGN = [
    ("Tezam.Parser", re.compile(r"tezam", re.I)),
    ("aidemy", re.compile(r"aidemy", re.I)),
    ("Qoder i18n", re.compile(r"i18n|перевод интерфейс|локализ", re.I)),
    ("scan_internet", re.compile(r"scan_internet", re.I)),
    ("Microservice-Template", re.compile(r"microservice", re.I)),
    ("cloudflare/Workers", re.compile(r"cloudflare|wrangler", re.I)),
    ("Hugging Face", re.compile(r"huggingface|hf-cli", re.I)),
]
OWN = re.compile(r"strata|q36|qwen3|3060\s?ti|llama|ggml|engine|mtp|gdn|super-chunk", re.I)


def scan_foreign(root):
    archive = os.path.join(root, "archive")
    rows = []
    for dirpath, _dirnames, names in os.walk(archive):
        for name in sorted(names):
            if not name.lower().endswith(".md"):
                continue
            path = os.path.join(dirpath, name)
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            rel = os.path.relpath(path, root).replace("\\", "/")
            own = len(OWN.findall(text))
            marks = {}
            for label, rx in FOREIGN:
                n = len(rx.findall(text))
                if n:
                    marks[label] = n
            if not marks:
                continue
            top = max(marks.items(), key=lambda kv: kv[1])
            first = text.splitlines()[0][:120] if text.splitlines() else ""
            in_title = any(rx.search(first) for _label, rx in FOREIGN)
            score = sum(marks.values())
            main = score >= 3 and score > own
            rows.append(
                {
                    "file": rel,
                    "own_hits": own,
                    "foreign": marks,
                    "foreign_total": score,
                    "top": top[0],
                    "title": first,
                    "marker_in_first_line": in_title,
                    "main_topic": main,
                }
            )
    return rows


def selftest():
    ok = []
    tmp = tempfile.mkdtemp(prefix="dsa-selftest-")
    scripts = os.path.join(tmp, "scripts")
    archive = os.path.join(tmp, "archive")
    os.makedirs(scripts)
    os.makedirs(archive)
    with open(os.path.join(scripts, "a.ps1"), "w", encoding="utf-8") as fh:
        fh.write('$t = "ghp_" + ("A" * 36)\n')
        fh.write('$u = "ghp_Aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"\n')
        fh.write('$v = $env:GITHUB_TOKEN  # token=<from environment>\n')
        fh.write('Write-Host "password: changeme"\n')
        fh.write('Write-Host "password = secrets.GITHUB_TOKEN"\n')
    with open(os.path.join(scripts, "b.py"), "w", encoding="utf-8") as fh:
        fh.write('import subprocess\ncreds = run(["git", "credential", "fill"])\n')
        fh.write('KEY = "sk-" + "Z" * 30\n')
        fh.write('KEY2 = "sk-ABCDEFGHIJKLMNOPQRST1234"\n')
        fh.write('h = {"Authorization": "Bearer " + os.environ["T"]}\n')
        fh.write('SIGS = ["sk-ant-" + "[A-Za-z0-9]{16,}"]  # detector list, not a key\n')
        fh.write('LEAK = re.compile(r"ghp_" + "[A-Za-z0-9]{36}")\n')
        fh.write('REV = "a7f3c9d21e4b6f08537ca1b9d4e2f6c8a0b3d7e9"  # git commit sha in a log line\n')
    with open(os.path.join(archive, "c.md"), "w", encoding="utf-8") as fh:
        fh.write("# Tezam.Parser notes\n\ntezam tezam tezam\n\n")
        fh.write("[ok](../scripts/a.ps1) [dead](../scripts/zzz.ps1) [web](https://example.com/x)\n")
        fh.write("[absent](file:///Z:/nope/file.md) code noise: sys.modules[__name__].get(\"zh\")\n")
        fh.write("[shown](…/blob/main/docs/index.html) [word](url)\n")
    live = "file:///" + os.path.join(scripts, "a.ps1").replace("\\", "/").lstrip("/")
    with open(os.path.join(archive, "c.md"), "a", encoding="utf-8") as fh:
        fh.write("[live absolute](%s)\n" % live)
        fh.write("GH_TOKEN=ghp_QQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQ\n")
    s_files, s_hits = scan_tree(tmp, "scripts")
    a_files, a_hits = scan_tree(tmp, "archive")
    files, hits = s_files + a_files, s_hits + a_hits
    for h in hits:
        print("FIX %s:%d %s/%s %s" % (h["file"], h["line"], h["pattern"], h["kind"], h["mask"]))
    kinds = collections.Counter(h["kind"] for h in hits)
    got = {(h["pattern"], h["kind"]) for h in hits}
    assert ("ghp_", "literal") in got, got
    assert ("sk-", "literal") in got, got
    assert ("token=", "indirect") in got, got
    assert ("password", "placeholder") in got, got
    assert ("password", "reference") in got, got
    assert ("Authorization:", "indirect") in got, got
    assert ("split-concat", "split") in got, got
    assert ("split-concat", "signature") in got, got
    n_split = sum(1 for h in hits if h["kind"] == "split")
    n_head = sum(1 for h in hits if h["kind"] == "header")
    n_sig = sum(1 for h in hits if h["kind"] == "signature")
    assert n_split == 2, ("key-signature concatenations", n_split)
    assert n_head == 1, ("header concatenations must not count as literals", n_head)
    assert n_sig == 2, ("detector lines", n_sig)
    assert ("ghp_", "keyword") not in got, "the concatenated ghp_ literal must not look like a bare keyword"
    assert ("extra-shape", "hash") in got, ("a git sha must not be reported as a secret", got)
    assert all(len(h["mask"]) < 24 for h in hits), "mask must be short"
    arc = [h for h in hits if h["area"] == "archive"]
    assert {h["pattern"] for h in arc} >= {"ghp_", "token="}, ("archive md not scanned", arc)
    assert all(h["kind"] in ("literal", "keyword", "signature") for h in arc), arc
    blob = json.dumps(hits, ensure_ascii=False)
    assert "Q" * 12 not in blob, "token body from the archive fixture reached the report"
    assert "a7f3c9d21e4b6f08" not in blob, "even a non-secret hex blob must stay masked in the report"
    assert "A" * 12 not in blob and "Z" * 12 not in blob, "token body reached the report"
    assert "ghp_A" not in blob, "ghp_ literal reached the report"
    ok.append("secret patterns: %d hits, kinds=%s" % (len(hits), dict(kinds)))

    md, total, images, broken, absolute, pseudo = scan_links(tmp)
    assert total == 7 and len(md) == 1, (total, md)
    assert len(broken) == 2, broken
    urls = sorted(b["url"] for b in broken)
    assert urls == ["../scripts/zzz.ps1", "file:///Z:/nope/file.md"], urls
    assert len(absolute) == 3, absolute
    assert len(pseudo) == 2, pseudo
    ok.append("links: total=%d broken=%d absolute=%d pseudo=%d" % (total, len(broken), len(absolute), len(pseudo)))

    rows = scan_foreign(tmp)
    assert len(rows) == 1 and rows[0]["main_topic"] is True and rows[0]["top"] == "Tezam.Parser", rows
    ok.append("foreign: %s own=%s foreign=%s" % (rows[0]["file"], rows[0]["own_hits"], rows[0]["foreign_total"]))

    # sabotage control: a fixture with no dead link must yield zero broken links
    with open(os.path.join(archive, "c.md"), "w", encoding="utf-8") as fh:
        fh.write("[ok](../scripts/a.ps1)\n")
    _md2, total2, _i2, broken2, _a2, _p2 = scan_links(tmp)
    assert total2 == 1 and not broken2, (total2, broken2)
    ok.append("sabotage control: dead link removed -> broken=0")

    print("\n".join("selftest ok: " + line for line in ok))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    ap.add_argument("--json-out")
    ap.add_argument("--dump", default="", help="comma list of hard,broken,foreign")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.root or not os.path.isdir(args.root):
        print("root is required and must be a directory", file=sys.stderr)
        return 2
    s_files, s_hits = scan_tree(args.root, "scripts")
    a_files, a_hits = scan_tree(args.root, "archive")
    files, hits = s_files + a_files, s_hits + a_hits
    md, total, images, broken, absolute, pseudo = scan_links(args.root)
    rows = scan_foreign(args.root)
    domains = collections.Counter(
        url.split("/")[2]
        for _f, url in absolute
        if "//" in url and not url.lower().startswith("file:")
    )
    schemes = collections.Counter(url.split(":")[0].lower() for _f, url in absolute)
    matrix = collections.Counter((h["pattern"], h["kind"]) for h in hits)
    hard = [h for h in hits if h["kind"] in ("literal", "split")]
    hard_by_file = collections.Counter(h["file"] for h in hard)
    main_rows = [r for r in rows if r["main_topic"]]
    by_top = collections.Counter(r["top"] for r in main_rows)
    payload = {
        "scanned_scripts": len(s_files),
        "scanned_archive_files": len(a_files),
        "archive_md": len(md),
        "secret_hits": hits,
        "links_total": total,
        "links_image": images,
        "links_broken": broken,
        "links_absolute": absolute,
        "links_pseudo": pseudo,
        "foreign": rows,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
    summary = {
        "scanned_scripts": len(s_files),
        "scanned_archive_files": len(a_files),
        "archive_md": len(md),
        "secret_hits": len(hits),
        "secret_by_kind_area": {
            "%s/%s" % (a, k): n
            for (a, k), n in collections.Counter((h["area"], h["kind"]) for h in hits).most_common()
        },
        "secret_by_kind": dict(collections.Counter(h["kind"] for h in hits)),
        "secret_matrix": {"%s/%s" % (p, k): n for (p, k), n in sorted(matrix.items())},
        "hard_hits_files": dict(hard_by_file.most_common(12)),
        "hard_total": len(hard),
        "hard_hit_list": [
            {"file": h["file"], "line": h["line"], "pattern": h["pattern"],
             "kind": h["kind"], "mask": h["mask"], "context": h["context"]}
            for h in hard
        ],
        "links_total": total,
        "links_image": images,
        "links_broken": len(broken),
        "broken_top": dict(collections.Counter(b["url"] for b in broken).most_common(15)),
        "broken_by_file": dict(collections.Counter(b["file"] for b in broken).most_common(15)),
        "broken_files": len({b["file"] for b in broken}),
        "links_absolute": len(absolute),
        "links_pseudo": len(pseudo),
        "schemes": dict(schemes),
        "domains": dict(domains.most_common(20)),
        "foreign_files": len(rows),
        "foreign_main": len(main_rows),
        "foreign_by_top": dict(by_top),
        "foreign_main_list": [
            {"file": r["file"], "own": r["own_hits"], "foreign_total": r["foreign_total"],
             "top": r["top"], "foreign": r["foreign"], "title": r["title"],
             "marker_in_first_line": r["marker_in_first_line"]}
            for r in sorted(main_rows, key=lambda r: -r["foreign_total"])
        ],
        "json_out": args.json_out or "",
    }
    counts = {k: v for k, v in summary.items() if k not in ("hard_hit_list", "foreign_main_list")}
    print(json.dumps(counts, ensure_ascii=False, indent=1))
    for section in (args.dump or "").split(","):
        if section == "hard":
            for h in summary["hard_hit_list"]:
                print("HARD %s:%d %s/%s %s | %s" % (h["file"], h["line"], h["pattern"], h["kind"], h["mask"], h["context"]))
        elif section == "broken":
            for b in broken:
                print("BROKEN %s -> %s [%s]" % (b["file"], b["url"], b.get("kind_link", "rel")))
        elif section == "foreign":
            for r in summary["foreign_main_list"]:
                print("FOREIGN %s own=%d for=%d top=%s title=%s" % (r["file"], r["own"], r["foreign_total"], r["top"], r["title"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
