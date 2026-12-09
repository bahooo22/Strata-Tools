import hashlib
import os
import re
import subprocess
import sys

PKG = r"C:/Projects/Strata-3060Ti/tmp/log2md-package"
DOCS = r"C:/Projects/Strata-3060Ti/docs"
PRIS = r"E:/tmp/log2md/pristine-A"
BASE = "c9db1c0"
CLAIM = {
    "log_to_md.py": (636, 34529, "7295853fcd95"),
    "test_log_to_md.py": (185, 8637, "e9ef0751d72c"),
    "PATCH.diff": (833, 44274, "30416a7f8444"),
}


def sha12(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def measure(path):
    with open(path, "rb") as f:
        raw = f.read()
    return len(raw.splitlines()), len(raw), sha12(path)


def git(args, cwd):
    r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def added_from_patch(patch_path, name):
    out, inside = [], False
    with open(patch_path, "rb") as f:
        for line in f.read().split(b"\n"):
            s = line.decode("utf-8", "replace")
            if s.startswith("+++ b/"):
                inside = s[6:].strip() == name
                continue
            if s.startswith("diff --git "):
                continue
            if inside and s.startswith("+"):
                out.append(s[1:])
    return "\n".join(out) + ("\n" if out else "")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    print("== 1. отпечатки против заявленных H")
    bad = 0
    for name, (ln, by, sh) in CLAIM.items():
        p = os.path.join(PKG, name)
        if not os.path.exists(p):
            print("  %-20s ОТСУТСТВУЕТ" % name)
            bad += 1
            continue
        al, ab, ash = measure(p)
        ok = (al == ln and ab == by and ash == sh)
        bad += 0 if ok else 1
        print("  %-20s строк %d (заявл %d) байт %d (заявл %d) sha %s (заявл %s) %s"
              % (name, al, ln, ab, by, ash, sh, "СОВПАЛО" if ok else "РАСХОЖДЕНИЕ"))
    print("  расхождений: %d" % bad)

    print("== 2. PATCH.diff против самих файлов")
    pj = os.path.join(PKG, "PATCH.diff")
    for name in ("log_to_md.py", "test_log_to_md.py"):
        rec = added_from_patch(pj, name)
        with open(os.path.join(PKG, name), "rb") as f:
            real = f.read().decode("utf-8", "replace")
        raw_eq = rec == real
        lf_eq = rec.replace("\r\n", "\n") == real.replace("\r\n", "\n")
        print("  %-20s побайтово %s  после канонизации CRLF %s  (патч %d зн. / файл %d зн.)"
              % (name, raw_eq, lf_eq, len(rec), len(real)))

    if mode == "check":
        return

    print("== 3. pristine-база %s" % BASE)
    if os.path.exists(PRIS):
        import shutil
        shutil.rmtree(PRIS)
    os.makedirs(os.path.dirname(PRIS), exist_ok=True)
    rc, out, err = git(["-c", "core.autocrlf=false", "archive", BASE], DOCS)
    with open(os.path.join(os.path.dirname(PRIS), "base.tar"), "wb") as f:
        f.write(out.encode("latin-1", "keepascii") if not isinstance(out, bytes) else out)
    print("  git archive rc=%s (%s)" % (rc, err[:120] if err else "ok"))


if __name__ == "__main__":
    main()
