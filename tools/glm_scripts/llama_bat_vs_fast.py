#!/usr/bin/env python3
"""Сверка батников llama из черновиков с эталонными harness/scripts/run_llama_fast_*.bat.

Печатает для каждого черновика таблицу «флаг / файл:строка черновика / значение / как в эталоне».
Сопоставление - по окну: run_llama_<slug>_64k.bat против run_llama_fast_64k.bat; если эталона для
окна нет, так и пишет. Ничего не исправляет и не записывает в дерево.

Запуск: python llama_bat_vs_fast.py [--selftest]
"""
import pathlib
import re
import sys

DRAFTS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts")
REF = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\harness\scripts")
# именно эти флаги названы в задании; SERVER и MODEL смотрим отдельно как «путь exe / путь модели»
FLAGS = ["-c", "--n-cpu-moe", "-ngl", "-fa", "--flash-attn", "-ctk", "-ctv", "-ub", "-b",
         "--load-mode", "-t", "-tb", "--port", "--host", "--parallel", "--cont-batching",
         "--ctx-size", "-m", "--model", "--temp", "--top-p", "--top-k", "--min-p", "--jitter"]
SET_RE = re.compile(r'set\s+"?([A-Za-z0-9_]+)=(.*?)"?\s*$', re.I)
WIN_RE = re.compile(r"_(\d+k)\b")


def parse(path):
    """(vars, {флаг: (значение, номер строки)}). Значения разворачиваются по set-переменным;
    батник-обёртка разбирается по файлу, где реально стоят флаги."""
    real, _ = resolve_bat(path)
    vars_, flags = {}, {}
    for n, raw in enumerate(real.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = raw.rstrip()
        if not line or line.lstrip().startswith(("rem", "REM", "@echo", "::")):
            continue
        m = SET_RE.search(line)
        if m:
            vars_[m.group(1).upper()] = m.group(2)
            continue
        body = expand(line, vars_)
        toks = [t for t in re.split(r'[\s\^"]+', body.rstrip(" ^\t")) if t]
        i = 0
        while i < len(toks):
            t = toks[i]
            if t in FLAGS:
                val = "" if i + 1 >= len(toks) or toks[i + 1].startswith("-") else toks[i + 1]
                flags.setdefault(t, (val, n))
                i += 2 if val else 1
                continue
            if t.startswith("--") and "=" in t:
                k, v = t.split("=", 1)
                flags.setdefault(k, (v, n))
            i += 1
    return vars_, flags


def expand(text, vars_):
    for _ in range(6):
        new = re.sub(r"%([A-Za-z0-9_]+)%", lambda m: vars_.get(m.group(1).upper(), m.group(0)), text)
        if new == text:
            return text
        text = new
    return text


CALL_RE = re.compile(r'call\s+"?%~dp0([^"\s]+\.bat)"?', re.I)


def resolve_bat(path):
    """Батник-обёртка (роль fast_<geral/coder> ссылается на основной скрипт) разворачивается
    в тот файл, где реально лежат флаги; иначе возвращаем сам файл."""
    hops = []
    for _ in range(4):
        text = path.read_text(encoding="utf-8", errors="replace")
        m = CALL_RE.search(text)
        if not m:
            return path, hops
        nxt = path.parent / m.group(1)
        if not nxt.is_file():
            return path, hops + [f"нет цели {m.group(1)}"]
        hops.append(f"обёртка -> {nxt.name}")
        path = nxt
    return path, hops + ["слишком длинная цепочка call"]


def kind(path_ref):
    """Как уложен путь запуска: по значению переменной exe (а не по тексту файла - иначе
    неиспользуемый `set ROOT=%~dp0..` даёт ложный «корень от скрипта»)."""
    real, _ = resolve_bat(path_ref)
    for raw in real.read_text(encoding="utf-8", errors="replace").splitlines():
        m = SET_RE.search(raw.rstrip())
        if not m or m.group(1).upper() not in ("SERVER", "EXE", "BIN", "LLAMA"):
            continue
        val = m.group(2)
        if "%~dp0" in val:
            return "корень от расположения скрипта (%~dp0)"
        if "%ROOT%" in val:
            return "корень от %ROOT%"
        if re.match(r"^[A-Za-z]:[\\/]", val):
            return "абсолютный путь"
        return f"иное ({val[:40]})"
    return "переменная exe не найдена"


def window(name):
    m = WIN_RE.search(name)
    return m.group(1) if m else None


def compare(draft, ref, alts, out):
    dreal, dhops = resolve_bat(draft)
    _, df = parse(draft)
    rreal, rhops = resolve_bat(ref) if ref else (None, [])
    _, rf = parse(ref) if ref else ({}, {})
    head = f"\n### {draft.name}"
    if dhops:
        head += f" [{' | '.join(dhops)}]"
    head += f"  <->  {ref.name if ref else 'ЭТАЛОНА run_llama_fast_' + str(window(draft.name)) + ' НЕТ'}"
    if rhops:
        head += f" [{' | '.join(rhops)}]"
    out.append(head)
    out.append(f"  укладка пути: черновик = {kind(draft)}" + (f", эталон = {kind(ref)}" if ref else ""))
    rows = nofmt = 0
    if ref and kind(draft) != kind(ref):
        rows += 1
        out.append(f"  {'укладка SERVER':<14} {dreal.name}  {kind(draft):<38} | "
                   f"{rreal.name}  {kind(ref):<22} РАСХОЖДЕНИЕ")
    for fl in FLAGS:
        if fl not in df and fl not in rf:
            continue
        dv, dl = df.get(fl, ("<нет>", 0))
        rv, rl = rf.get(fl, ("<нет>", 0))
        if not ref:
            verdict = "эталона нет"
        elif fl in ("-m", "--model"):
            verdict = "модель по slug - расхождение ожидаемое" if dv != rv else "совпадает"
        elif dv == "<нет>" or rv == "<нет>":
            verdict = "ЕСТЬ ТОЛЬКО В ОДНОМ"
        elif dv == rv:
            verdict = "совпадает"
        else:
            verdict = "РАСХОЖДЕНИЕ"
        if verdict in ("РАСХОЖДЕНИЕ", "ЕСТЬ ТОЛЬКО В ОДНОМ"):
            rows += 1
        elif verdict == "эталона нет":
            nofmt += 1
        at = f"{dreal.name}:{dl}" if dl else dreal.name
        rt = f"{rreal.name}:{rl}" if (ref and rl) else (rreal.name if ref else "-")
        out.append(f"  {fl:<14} {at:<38} {dv:<22} | {rt:<34} {rv:<22} {verdict}")
    out.append(f"  расходится с эталоном (только реальные дефекты): {rows}"
               + (f"; флагов без fast-эталона: {nofmt}" if nofmt else ""))
    if alts:
        line = "  другие эталоны того же окна:"
        for p in alts:
            _, f = parse(p)
            def g(k, f=f):
                return f.get(k, ("<нет>", 0))[0]
            line += f"\n    {p.name:<34} c={g('-c')} ncmoe={g('--n-cpu-moe')} ub={g('-ub')} b={g('-b')} " \
                    f"fa={g('-fa')} kv={g('-ctk')}/{g('-ctv')} model={pathlib.Path(g('-m')).name}"
        out.append(line)


def selftest():
    """Саботаж-контроль: парсер видит значение после флага, различает подменённое число,
    не путает абсолютный путь с корнем от скрипта, не теряет флаг в строке с `^`
    и разворачивает батник-обёртку в файл с флагами."""
    bad = 0
    tmp = pathlib.Path(r"E:\tmp\llama-bat-selftest")
    tmp.mkdir(parents=True, exist_ok=True)
    a = tmp / "a.bat"
    a.write_text('@echo off\r\nset "ROOT=%~dp0.."\r\nset "SERVER=%ROOT%\\x\\llama-server.exe"\r\n'
                 '"%SERVER%" -m "M.gguf" -c 65536 --n-cpu-moe 26 -ngl 99 ^\r\n'
                 '-ctk q4_0 -ctv q4_0 -fa on -ub 2048 -b 2048 --load-mode none ^\r\n'
                 '--host 127.0.0.1 --port 8081 -t 6 -tb 8\r\n', encoding="utf-8")
    _, f = parse(a)
    for flag, want in [("-c", "65536"), ("--n-cpu-moe", "26"), ("-ngl", "99"), ("-ub", "2048"),
                       ("-b", "2048"), ("-ctk", "q4_0"), ("-ctv", "q4_0"), ("-fa", "on"),
                       ("-t", "6"), ("-tb", "8"), ("--port", "8081"), ("--load-mode", "none")]:
        if f.get(flag, ("", 0))[0] != want:
            print(f"selftest: {flag} разобрано как {f.get(flag)}, ждали {want}")
            bad += 1
    wrap = tmp / "wrap.bat"
    wrap.write_text('@echo off\r\ncall "%~dp0a.bat" %%*\r\n', encoding="utf-8")
    if parse(wrap)[1].get("--n-cpu-moe", ("", 0))[0] != "26":
        print("selftest: обёртка не развёрнута - флаги основного скрипта потеряны")
        bad += 1
    if kind(wrap) != "корень от %ROOT%":
        print(f"selftest: укладка пути в обёртке определена неверно - {kind(wrap)}")
        bad += 1
    b = tmp / "b.bat"
    b.write_text(a.read_text(encoding="utf-8").replace("--n-cpu-moe 26", "--n-cpu-moe 28"), encoding="utf-8")
    out = []
    compare(a, b, [], out)
    body = "\n".join(out)
    if "--n-cpu-moe" not in body or "РАСХОЖДЕНИЕ" not in body:
        print("selftest: подмена 26->28 не поймана меркой - она бы молчала и на настоящем дереве")
        bad += 1
    if "расходится с эталоном (только реальные дефекты): 1" not in body:
        print(f"selftest: счётчик реальных расхождений врал при одном подменённом флаге:\n{body}")
        bad += 1
    noref = []
    compare(a, None, [], noref)
    if "расходится с эталоном (только реальные дефекты): 0" not in "\n".join(noref):
        print("selftest: без эталона счётчик считает отсутствием, а не дефектом - "
              "160k-строки раздули бы сводку")
        bad += 1
    lay = tmp / "lay.bat"
    # тот же запуск, но SERVER абсолютным путём:write_text переводит \n в os.linesep,
    # поэтому подменой по прочитанному тексту тут управлять нельзя - пишем файл целиком
    lay.write_text('@echo off\r\nset "SERVER=C:\\x\\llama-server.exe"\r\n'
                   '"%SERVER%" -m "M.gguf" -c 65536 --n-cpu-moe 26 -ngl 99 ^\r\n'
                   '-ctk q4_0 -ctv q4_0 -fa on -ub 2048 -b 2048 --load-mode none\r\n', encoding="utf-8")
    lay_out = []
    compare(lay, a, [], lay_out)
    if "укладка SERVER" not in "\n".join(lay_out):
        print("selftest: абсолютный путь против %ROOT% не помечен расхождением укладки")
        bad += 1
    c = tmp / "c.bat"
    # корневая переменная осталась в файле, но к запуску не приводится: expect «абсолютный путь»
    c.write_text(a.read_text(encoding="utf-8").replace('set "SERVER=%ROOT%\\x\\llama-server.exe"',
                                                       'set "SERVER=C:\\x\\llama-server.exe"'),
                 encoding="utf-8")
    if kind(c) != "абсолютный путь":
        print(f"selftest: абсолютный путь опознан как {kind(c)} - мерка смотрит в текст файла, а не в exe")
        bad += 1
    # другая модель - НЕ дефект: вердикт «ожидаемое», и в счётчике настоящего 0
    d = tmp / "d.bat"
    d.write_text(a.read_text(encoding="utf-8").replace('-m "M.gguf"', '-m "OTHER.gguf"'), encoding="utf-8")
    out2 = []
    compare(a, d, [], out2)
    body2 = "\n".join(out2)
    if "ожидаемое" not in body2:
        print("selftest: смена модели не помечена как ожидаемая - мерка раздувает список дефектов")
        bad += 1
    if "расходится с эталоном (только реальные дефекты): 0" not in body2:
        print("selftest: смена модели залезла в счётчик: " +
              next((l for l in out2 if "расходится с эталоном" in l), "строки счётчика нет"))
        bad += 1
    if window("run_llama_heretic-q4km_128k.bat") != "128k":
        print("selftest: окно из имени не извлекается")
        bad += 1
    print("selftest: OK, парсер, обёртки, укладка пути, детект подмены и окно проверены"
          if bad == 0 else f"selftest: ПРОВАЛ кейсов {bad}")
    return 1 if bad else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    drafts_dir, ref_dir = DRAFTS, REF
    for flag, val in (("--dir", "dir"), ("--ref", "ref")):
        if flag in sys.argv:
            target = pathlib.Path(sys.argv[sys.argv.index(flag) + 1])
            if val == "dir":
                drafts_dir = target
            else:
                ref_dir = target
    drafts = sorted(drafts_dir.glob("run_llama_*.bat"))
    pool = sorted(ref_dir.glob("run_llama_*.bat"))
    windows = sorted({window(p.name) for p in pool if window(p.name)},
                     key=lambda w: int(w[:-1]))
    exact = [w for w in windows if (ref_dir / f"run_llama_fast_{w}.bat").is_file()]
    out = [f"черновиков батников: {len(drafts)}  ({drafts_dir})",
           f"эталонных run_llama_fast_<окно>.bat: {len(exact)} (окна {', '.join(exact)}); "
           f"окон без fast-эталона: {', '.join(w for w in windows if w not in exact)}"]
    total = 0
    for d in drafts:
        w = window(d.name) or ""
        ref = ref_dir / f"run_llama_fast_{w}.bat"
        ref = ref if ref.is_file() else None
        alts = [p for p in pool if window(p.name) == w and p != ref
                and not p.name.startswith("run_llama_fast_")]
        compare(d, ref, alts, out)
        twin = ref_dir / d.name
        if twin.is_file():
            out.append(f"\n  --- тот же slug уже лежит в {ref_dir.name}: сверка черновика с ним ---")
            compare(d, twin, [], out)
    total = sum(int(m) for m in re.findall(r"расходится с эталоном \(только реальные дефекты\): (\d+)",
                                           "\n".join(out)))
    out.append(f"\nИТОГО реальных расхождений по всем сравнениям: {total}")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
