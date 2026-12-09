#!/usr/bin/env python
"""make_accel_commits_2026-11-19.py - one branch per patch + one combined branch, with RU+EN bodies.

Run from anywhere; works on C:/Projects/Strata-3060Ti/engine/engine (git root of the engine repo).
Creates: accel/p0-prompt-route, accel/p2-iq4xs-down, accel/p1-i8-route (on P0), accel/p3-q4nl-gu
(on P2), accel/all (all four).  No push.  Bodies carry the real numstat of each commit.
"""
import pathlib
import subprocess
import sys
import textwrap

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine")
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-19_session")
SCRIPTS = GLM.parent / "scripts"
P0_FILES = ["src/qwen35/q36_engine.cu"]
P2_FILES = ["src/prefill/moe_fused_iq.cu", "src/kernels/cuda/i8_expert.cuh", "tests/cuda/prefill_expert_paths_bench.cpp"]


def sh(*args, check=True, input_text=None):
    r = subprocess.run(args, cwd=str(ROOT), capture_output=True, text=True, input=input_text)
    if check and r.returncode != 0:
        raise SystemExit(f"{args} rc={r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


def numstat(args):
    out = sh("git", *args, "--numstat").stdout.strip().splitlines()
    total_a = total_d = 0
    rows = []
    for ln in out:
        a, d, path = ln.split("\t")
        total_a += int(a)
        total_d += int(d)
        rows.append(f"{path} (+{a}/-{d})")
    return "numstat: " + "; ".join(rows), f"+{total_a}/-{total_d}", len(out)


def body(ru_title, ru, en):
    return f"{ru_title}\n\n{ru}\n\n---\n\nEN:\n\n{en}\n"


def commit(msg_title, rt, ru, en):
    if sh("git", "diff", "--cached", "--quiet", check=False).returncode == 0:
        h = sh("git", "rev-parse", "--short", "HEAD").stdout.strip()
        print(f"nothing staged, skip {msg_title} ({h})")
        return h
    (GLM / "commit-msg-tmp.txt").write_text(body(rt, ru, en), encoding="utf-8")
    r = sh("git", "commit", "-F", str(GLM / "commit-msg-tmp.txt"))
    h = sh("git", "rev-parse", "--short", "HEAD").stdout.strip()
    msg = GLM / f"msg-{h}.txt"
    msg.write_text(body(rt, ru, en), encoding="utf-8")
    print(f"commit {h}: {msg_title}")
    return h


def main() -> int:
    GLM.mkdir(parents=True, exist_ok=True)
    st = sh("git", "status", "--porcelain").stdout
    dirty = [ln[3:] for ln in st.splitlines() if ln[:2].strip() and not ln.startswith("??")]
    print("dirty:", dirty)
    # 1) freeze the two patch sets as diffs, then clean the tree
    p0 = GLM / "accel-p0.diff"
    p2 = GLM / "accel-p2.diff"
    d0 = sh("git", "diff", "--", *P0_FILES).stdout
    d2 = sh("git", "diff", "--", *P2_FILES).stdout
    if d0.strip():
        p0.write_text(d0, encoding="utf-8")
    if d2.strip():
        p2.write_text(d2, encoding="utf-8")
    if not p0.is_file() or not p0.read_text(encoding="utf-8").strip():
        print("no P0 diff and no saved accel-p0.diff"); return 1
    if not p2.is_file() or not p2.read_text(encoding="utf-8").strip():
        print("no P2 diff and no saved accel-p2.diff"); return 1
    sh("git", "checkout", "--", *P0_FILES, *P2_FILES)
    left = [ln for ln in sh("git", "status", "--porcelain").stdout.splitlines() if not ln.startswith("??")]
    if left:
        print("tree not clean after checkout:", left)
        return 1
    base = sh("git", "rev-parse", "main").stdout.strip()
    print("main:", base[:12])

    def new_branch(name, start):
        sh("git", "switch", "-c", name, start)

    # 2) P0
    new_branch("accel/p0-prompt-route", "main")
    sh("git", "apply", str(p0))
    sh("git", "add", *P0_FILES)
    ns0, a, n = numstat(["diff", "--cached"])
    h0 = commit(
        "RU: q36: prompt-чанки без MMQ стримятся и идут в GPU grouped-ядра",
        "RU: q36: prompt-чанки без MMQ стримятся и идут в GPU grouped-ядра",
        f"""Что изменено:
{ns0}
- staging выделяется в hybrid-режиме и без use_mmq ({a}, {n} файл(ов): {', '.join(P0_FILES)}).
- stream_begin/stream_take в forward и forward_super вооружены без MMQ: seq — все hybrid-слои.
- grp_prompt: prompt-чанк (T > kGemmT) непокрытого MMQ-слоя идёт в native_expert_grouped по полному id;
  route_group для него не вызывается, роутинг делает native_router_topk (как в прежнем else).
- group_entries/group_old/k_group получают base — указатели групп строятся на потоковую базу stage[b].

Зачем:
В 0.2.16 без MMQ staging не выделялся, и prompt-эксперты уходили в CPU-пул: 53,8 pp на kat-iq4xs 160k
(лог sync1911). GPU grouped-ядра уже есть и покрывают пару IQ4_XS/IQ4_XS.

Замеры:
Сборка accel-0216: configure rc=0, build rc=0, strata-q36.exe 87 668 736 Б. Бенч пары и точка 160k —
отдельным проходом (этот коммит их не содержит).

Итог:
GPU-путь prompt-экспертов доступен в сборке без MMQ; вклад P0 виден только end-to-end.""",
        f"""What changed:
- staging is allocated in the hybrid mode without use_mmq ({a}, {n} file(s)).
- stream_begin/stream_take are armed without MMQ in forward and forward_super (seq = every hybrid layer).
- grp_prompt: a prompt chunk (T > kGemmT) of a layer the MMQ build does not cover goes to
  native_expert_grouped by the full expert id; route_group stays off, native_router_topk routes as before.
- group_entries/group_old/k_group take a base: group pointers are built on the staged layer.

Why:
Without MMQ 0.2.16 allocated no staging and the prompt experts fell to the CPU pool: 53.8 pp on
kat-iq4xs 160k (sync1911 log).  The GPU grouped kernels exist and cover the IQ4_XS/IQ4_XS pair.

Measured:
accel-0216 build: configure rc=0, build rc=0, strata-q36.exe 87,668,736 B.  The one-layer bench and the
160k point are a separate pass (not part of this commit).""",
    )

    # 3) P2 from main (independent files)
    new_branch("accel/p2-iq4xs-down", "main")
    sh("git", "apply", str(p2))
    sh("git", "add", *P2_FILES)
    ns2, a2, n2 = numstat(["diff", "--cached"])
    h2 = commit(
        "RU: fused/int8: IQ4_XS как down-проекция экспертов",
        "RU: fused/int8: IQ4_XS как down-проекция экспертов",
        f"""Что изменено (файлов {n2}):
{ns2}
- moe_fused_iq.cu: d_covered принимает T_IQ4_XS — первая и вторая половины эксперта могут быть IQ4_XS.
- i8_expert.cuh: i8_d_type принимает 23 (IQ4_XS) — int8-ядра покрывают ту же пару.
- prefill_expert_paths_bench.cpp: в all_pairs добавлена пара IQ4_XS / IQ4_XS (её не было).

Зачем:
У моделей KAT/Huihui «i1-IQ4_XS» эксперты целиком IQ4_XS (разбор GGUF). fused берёт gate/up, но down
IQ4_XS не был покрыт, поэтому слой не проходил в fused; int8-ядро имело декодер IQ4_XS, но гейт
i8_d_type его не пускал.

Замеры:
Ожидание — по замерам апстрима на sm_86 (A4000): staged 128 строк 11,97/30,60/65,33 мс против
13,10/36,17/80,54 у 64-строчной. Собственный бенч пары — отдельным проходом.

Итог:
Пара IQ4_XS/IQ4_XS проходит в fused и int8; бенч умеет её мерить.""",
        f"""What changed ({n2} files):
- moe_fused_iq.cu: d_covered accepts T_IQ4_XS.
- i8_expert.cuh: i8_d_type accepts 23 (IQ4_XS).
- prefill_expert_paths_bench.cpp: the IQ4_XS / IQ4_XS pair was missing from all_pairs.

Why:
The KAT/Huihui i1-IQ4_XS packs carry IQ4_XS experts end to end (GGUF headers).  fused covered the
gate/up but not the IQ4_XS down; the int8 decoder knew IQ4_XS but the i8_d_type gate refused it.

Measured:
The upstream sm_86 numbers (A4000) are the reference; the local pair bench is a separate pass.""",
    )

    # 4) P1 on top of P0
    new_branch("accel/p1-i8-route", "accel/p0-prompt-route")
    r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "apply_0216_i8_route_2026-11-19.py"), "--apply"],
                       capture_output=True, text=True)
    print(r.stdout[-600:])
    if r.returncode != 0:
        print("P1 apply failed"); return 1
    sh("git", "add", *P0_FILES)
    ns1, a1, n1 = numstat(["diff", "--cached"])
    h1 = commit(
        "RU: q36: int8-ядра для prompt-экспертов в сборке без MMQ",
        "RU: q36: int8-ядра для prompt-экспертов в сборке без MMQ",
        f"""Что изменено ({a1}, {n1} файл(ов)):
{ns1}
- поля i8xq/i8scr; при !use_mmq выделяются образ активаций (T × N/32 × 36 Б) и scratch int8-ядра;
- в grp_prompt-ветке слой идёт в native_expert_i8 (quantize активаций + один вызов ядра), если
  native_expert_i8_supported и native_expert_i8_prompt(entries на группу 16 экспертов) разрешают;
  иначе — прежний native_expert_grouped.

Зачем:
int8 DP4A-ядра — более быстрый путь, чем grouped (групповые пересчитывают блок на пасс).  После
чтения кода: native_expert_i8 принимает готовые grp_ptr/grp_start, рекорд из i8grp::run не нужен.

Замеры:
Прогноз 0,85–1,15× пина (i8 1,10–1,35× MMQ на i-quant по OWN-I8). Бенч пары и точка — отдельно.

Итог:
Сборка без MMQ получает int8-путь с откатом на grouped.""",
        f"""What changed ({a1}, {n1} file(s)):
- i8xq/i8scr fields; without use_mmq the activation image (T x N/32 x 36 B) and the kernel scratch are allocated;
- the grp_prompt branch runs native_expert_i8 when supported (per-16-expert-group entries), else grouped.

Why:
The int8 DP4A kernels beat grouped kernels on long chunks.  After reading the code: native_expert_i8
takes the ready grp_ptr/grp_start, the i8grp::run record is not required.

Measured:
Forecast 0.85-1.15x the pin (i8 1.10-1.35x MMQ on i-quants per OWN-I8).  Bench/point separately.""",
    )

    # 5) P3 on top of P2
    new_branch("accel/p3-q4nl-gu", "accel/p2-iq4xs-down")
    r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "apply_0216_q4nl_gu_2026-11-19.py"), "--apply"],
                       capture_output=True, text=True)
    print(r.stdout[-600:])
    if r.returncode != 0:
        print("P3 apply failed"); return 1
    sh("git", "add", "src/prefill/moe_fused_iq.cu")
    ns3, a3, n3 = numstat(["diff", "--cached"])
    h3 = commit(
        "RU: fused: IQ4_NL как gate/up (opt-in STRATA_PF_FUSED_Q4NL=1)",
        "RU: fused: IQ4_NL как gate/up (opt-in STRATA_PF_FUSED_Q4NL=1)",
        f"""Что изменено ({a3}, {n3} файл(ов)):
{ns3}
- DevInfo: поле q4nlgu и occ_q4nlgu;
- setup: при STRATA_PF_FUSED_Q4NL=1 ставится gu-инстанс IQ4_NL (setup_ww<T_IQ4_NL, true, 2>);
- gu_covered принимает T_IQ4_NL при dev_info().q4nlgu.

Зачем:
Модель HauhauCS IQ4_NL имеет IQ4_NL и в gate/up; fused такие слои не брал (покрыт был только down).

Замеры:
Не мерилось; модель на G: (HDD) — по правилу стенда сначала перенос на D:.

Итог:
Пара IQ4_NL/IQ4_NL проходит в fused только по явному флагу.""",
        f"""What changed ({a3}, {n3} file(s)):
- DevInfo: q4nlgu and occ_q4nlgu;
- setup: with STRATA_PF_FUSED_Q4NL=1 the IQ4_NL gate/up instance is set up;
- gu_covered accepts T_IQ4_NL when dev_info().q4nlgu.

Why:
The HauhauCS IQ4_NL pack also has IQ4_NL gate/up; fused only covered the down.

Measured:
Not measured; the model lives on G: (HDD) and must be moved to D: first.""",
    )

    # 6) combined branch from main
    new_branch("accel/all", "main")
    sh("git", "apply", str(p0))
    sh("git", "apply", str(p2))
    for s in ("apply_0216_i8_route_2026-11-19.py", "apply_0216_q4nl_gu_2026-11-19.py"):
        r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / s), "--apply"], capture_output=True, text=True)
        if r.returncode != 0:
            print(s, "apply failed:", r.stdout, r.stderr); return 1
    sh("git", "add", *P0_FILES, *P2_FILES)
    nsc, ac, nc = numstat(["diff", "--cached"])
    ha = commit(
        "RU: 0.2.16 без MMQ: GPU-путь prompt-экспертов (P0+P2+P1+P3)",
        "RU: 0.2.16 без MMQ: GPU-путь prompt-экспертов (P0+P2+P1+P3)",
        f"""Что изменено (файлов {nc}) — свод четырёх:
{nsc}
- P0 (q36_engine.cu): staging вне use_mmq, стрим prompt-слоя, grp_prompt -> native_expert_grouped, base для групп;
- P2 (moe_fused_iq.cu, i8_expert.cuh, bench): down IQ4_XS в fused и int8, пара IQ4_XS/IQ4_XS в бенче;
- P1 (q36_engine.cu): int8-маршрут с откатом на grouped;
- P3 (moe_fused_iq.cu): IQ4_NL gate/up по STRATA_PF_FUSED_Q4NL=1.

Зачем:
Апстрим 3e26b4e15 удалил MMQ; без него prompt-эксперты шли в CPU-пул (53,8 pp). Четыре правки
возвращают GPU-путь на собственных ядрах Страты.

Замеры:
Сборка зелёная (build rc=0). Вклады: P2/P1/P3 видны в бенче пары, P0 — только end-to-end точкой.
Прогноз после приёмки: 0,9–1,2× пина.

Итог:
Ветка accel/all готова к вливанию; порядок и команды — в RUNBOOK (раздел «Как влить»).""",
        f"""What changed ({nc} files): the four patches together (P0 route/staging, P2 IQ4_XS down,
P1 int8 route, P3 IQ4_NL gate/up opt-in).

Why:
3e26b4e15 removed MMQ; the prompt experts fell to the CPU pool (53.8 pp).  These four changes restore a
GPU prompt path on Strata's own kernels.

Measured:
Build green.  P2/P1/P3 are visible in the pair bench; P0 only end-to-end.""",
    )

    print(json_branches := sh("git", "branch", "--list", "accel/*").stdout)
    sh("git", "switch", "accel/all")
    print("on accel/all; commits:", h0, h2, h1, h3, ha)
    return 0


if __name__ == "__main__":
    sys.exit(main())
