"""Предсказание конфликтов rebase меркой, а не рассуждением.

    python predict_rebase_conflicts_2026_11_08.py

Ветку pr-h2d-event-lifetime никто не отребейсил, и на вопрос "будет ли конфликт" раньше
отвечали текстом. Здесь ответ даёт git: берём файлы с кончика master, накладываем совестный
diff PR #31850 и смотрим коды возврата `git apply --check` / `git apply` по каждому файлу.

Заодно скрипт выдаёт дамп-базу для пересборки пакета соответствия: если diff лег, результат
- это и есть head после rebase, и compliance-патч надо собирать против него, а не против
старого head. Дампы кладутся в E:\\tmp\\rhb\\ с теми же именами, что читает
build_pr_patches_2026_11_08.py (переменные окружения PBP_LLAMA_DIR/PBP_REF/PBP_API_REPO/PBP_SUFFIX).

Только GET, git apply в отдельном scratch-дереве. Никаких коммитов в рабочие репозитории,
никакой компиляции и GPU, ничего не отправляется.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
TMP = r"E:\tmp"
RHB = os.path.join(TMP, "rhb")
TREE = os.path.join(TMP, "rebase-predict")
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
UA = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}
RAW = "https://raw.githubusercontent.com/ggml-org/llama.cpp"

PR = 31850
# rel-путь в репозитории -> имя дампа, которое читает генератор пакета
DUMPS = {
    "ggml/src/ggml-cuda/ggml-cuda.cu": "dump-ggml_src_ggml-cuda_ggml-cuda.cu",
    "ggml/src/ggml-backend.cpp": "dump-ggml_src_ggml-backend.cpp",
    "src/llama-context.cpp": "dump-src_llama-context.cpp",
    "tests/CMakeLists.txt": "dump-tests_CMakeLists.txt",
    "tests/test-cuda-upload-stream.cpp": "dump-tests_test-cuda-upload-stream.cpp",
    "docs/build.md": "cmp-ll-docs_build.md",
    "ggml/src/ggml-cuda/common.cuh": "dump-ggml_src_ggml-cuda_common.cuh",
    "ggml/src/ggml-cuda/vendors/hip.h": "dump-ggml_src_ggml-cuda_vendors_hip.h",
    "ggml/src/ggml-cuda/vendors/musa.h": "dump-ggml_src_ggml-cuda_vendors_musa.h",
}


def get_json(url: str):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except (urllib.error.HTTPError, urllib.error.URLError) as e:
        print(f"МЕРКА НЕ СНЯТА: {url} -> {e}", file=sys.stderr)
        return None


def fetch_raw(ref: str, rel: str, dst: str) -> bool:
    req = urllib.request.Request(f"{RAW}/{ref}/{rel}", headers={"User-Agent": UA["User-Agent"]})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        # 404 для файла, которого в master ещё нет (наш новый тест) - штатный случай
        print(f"  нет в master {rel}: HTTP {e.code}")
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "wb") as fh:
        fh.write(data)
    return True


def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def pr_diff(files, out_path):
    """Совестный unified diff из поля patch ответа /pulls/{n}/files.

    Строка `new file mode` обязательна: без неё git apply не распознаёт добавляемый файл
    и пытается открыть /dev/null как рабочую версию (-p1 срезает слэш -> "dev/null: No such
    file or directory").
    """
    chunks = []
    for f in files:
        status, p = f.get("status"), f.get("filename")
        patch = (f.get("patch") or "").replace("\r\n", "\n")
        if not patch:
            continue
        mode = {"added": "new file mode 100644", "removed": "deleted file mode 100644"}.get(status)
        src = "/dev/null" if status == "added" else f"a/{p}"
        dst = "/dev/null" if status == "removed" else f"b/{p}"
        head = f"diff --git a/{p} b/{p}\n" + (f"{mode}\n" if mode else "")
        body = patch if patch.endswith("\n") else patch + "\n"
        chunks.append(f"{head}--- {src}\n+++ {dst}\n{body}")
    text = "".join(chunks)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return len(chunks), text.count("\n")


def main() -> int:
    tip = get_json(f"{API}/repos/ggml-org/llama.cpp/commits?sha=master&per_page=1")
    if not isinstance(tip, list) or not tip:
        return 1
    ref = tip[0]["sha"]
    pr = get_json(f"{API}/repos/ggml-org/llama.cpp/pulls/{PR}")
    pf = get_json(f"{API}/repos/ggml-org/llama.cpp/pulls/{PR}/files?per_page=100")
    if not isinstance(pr, dict) or not isinstance(pf, list):
        return 1

    out = [f"# Предсказание конфликтов rebase #31850 на tip master (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", "",
           f"- tip master: `{ref[:10]}` | база PR: `{pr['base']['sha'][:10]}` | head PR: `{pr['head']['sha'][:10]}`",
           f"- файлы PR: {len(pf)}; совестный diff собран из поля `patch` ответа /pulls/files", ""]

    if os.path.isdir(TREE):
        shutil.rmtree(TREE, ignore_errors=True)
    os.makedirs(TREE, exist_ok=True)
    have = []
    for rel in DUMPS:
        tgt = os.path.join(TREE, *rel.split("/"))
        if fetch_raw(ref, rel, tgt):
            have.append(rel)
    out.append(f"- скачано файлов с tip master: {len(have)} из {len(DUMPS)} "
               f"(остальные создаёт сам PR)")

    diff_path = os.path.join(TMP, f"pr{PR}-on-tip.patch")
    n_files, n_lines = pr_diff(pf, diff_path)
    out.append(f"- diff PR: {n_files} файлов, {n_lines} строк патча -> `{diff_path}`")

    run(["git", "init", "-q"], cwd=TREE)
    run(["git", "add", "-A"], cwd=TREE)
    env = dict(os.environ, GIT_AUTHOR_NAME="rp", GIT_AUTHOR_EMAIL="rp@local",
               GIT_COMMITTER_NAME="rp", GIT_COMMITTER_EMAIL="rp@local")
    subprocess.run(["git", "-c", "core.autocrlf=false", "commit", "-q", "-m", "tip"],
                   cwd=TREE, capture_output=True, text=True, env=env)

    args = ["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf"]

    # пофайловая разбивка: чем именно закончился каждый файл.
    # ЗАПРИТИТЬ применять после общего apply: общий патч уже меняет дерево, и каждый
    # последующий --check обязан пасть с "patch failed" / "already exists" - это была
    # ложная тревога в первом зелёном прогоне (rc=1 на всех 8 файлах при rc=0 целиком).
    per = []
    for f in pf:
        rel = f.get("filename")
        if not f.get("patch"):
            continue
        single = os.path.join(TMP, f"pr{PR}-one-{rel.replace('/', '_')}.patch")
        _, n = pr_diff([f], single)
        rc1, l1 = run(args + ["apply", "--check", "-p1", single], cwd=TREE)
        run(args + ["apply", "-p1", single], cwd=TREE)
        # откат полного: checkout снимает modified, но добавленный файел остаётся
        # untracked и тогда общий apply падает с "already exists in working directory"
        run(args + ["checkout", "--", "."], cwd=TREE)
        run(args + ["clean", "-fdq"], cwd=TREE)
        per.append(f"  - `{rel}` +{f.get('additions')}/-{f.get('deletions')} [{f.get('status')}]"
                   f": apply --check rc={rc1}"
                   + ("" if rc1 == 0 else f" | {l1.strip().splitlines()[:1]}"))

    rc_check, log_check = run(args + ["apply", "--check", "-p1", diff_path], cwd=TREE)
    rc_apply, log_apply = run(args + ["apply", "-p1", diff_path], cwd=TREE)
    out.append(f"- `git apply --check`: rc={rc_check} | `git apply`: rc={rc_apply}")
    if log_check.strip():
        out.append("  вывод проверки:")
        for ln in log_check.strip().splitlines()[:20]:
            out.append(f"    {ln}")
    out.extend(per)

    os.makedirs(RHB, exist_ok=True)
    copied = 0
    if rc_apply == 0:
        for rel, name in DUMPS.items():
            src = os.path.join(TREE, *rel.split("/"))
            if os.path.exists(src):
                shutil.copyfile(src, os.path.join(RHB, name))
                copied += 1
        out.append(f"- итог: diff лег на tip целиком, дамп-база для пересборки compliance-патча "
                   f"собрана в `{RHB}` ({copied} файлов)")
    else:
        out.append(f"- итог: diff НЕ лёг целиком (rc={rc_apply}) - это и есть реальные конфликты rebase; "
                   f"`{RHB}` не заполнен, compliance-патч против новой базы надо собирать после "
                   f"ручного разрешения")

    out.append("")
    out.append("## Как пересобрать пакет против этой базы")
    out.append("```")
    out.append("set PBP_LLAMA_DIR=E:\\tmp\\rhb")
    out.append(f"set PBP_REF={ref}")
    out.append("set PBP_API_REPO=ggml-org/llama.cpp")
    out.append("set PBP_SUFFIX=-rebased")
    out.append("python glm\\scripts\\build_pr_patches_2026_11_08.py")
    out.append("```")

    dig = "\n".join(out) + "\n"
    dst = SESS / "rebase-predict-2026-11-08.md"
    dst.write_text(dig, encoding="utf-8", newline="\n")
    print(f"дайджест: {dst} байт {len(dig.encode('utf-8'))} apply_rc={rc_apply} дампов={copied}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
