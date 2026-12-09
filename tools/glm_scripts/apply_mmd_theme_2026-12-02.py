# -*- coding: utf-8 -*-
"""#87: применяет CSS-слой темы палитры mermaid к docs/style.css.

Режимы: --check (гейты + сверка со сборкой), --apply (запись), --verify (сверка),
--patch-r2 (долить правило подложки в уже изменённый файл), --selftest.
Якорь-подстрока обязан встречаться ровно один раз; блок идемпотентен (повторный
--apply не меняет файл). Файл работает в CRLF, поэтому вставка пишется в \\r\\n.
Базой --verify и --patch-r2 служит HEAD-версия (носитель), а не рабочее дерево:
файл перезаписывается сборкой только если в живом нет ни одной строки, которой нет
в сборке, - то есть правка добавляет и не затирает чужое.
"""
import argparse
import hashlib
import os
import subprocess
import sys

TARGET = "C:/Projects/Strata-3060Ti/docs/style.css"
ANCHOR = (".mermaid-source code, .mermaid-fallback code "
          "{ font: 12.5px/1.5 var(--mono); white-space: pre; }")
MARK = "/* #87: тема палитры mermaid"

BLOCK = """
/* #87: тема палитры mermaid. 12.3.0 инжектирует в каждый svg собственный <style> с
   зафиксированной светлой палитрой, поэтому в тёмной теме подписи рёбер дают 1,17:1,
   маркеры связей 1,21:1, а светлые залипки занимают до 79,9 % площади; в светлой теме
   пастельные контуры уровня 400 дают 1,51-2,98:1 (норма 3,00). В локальном бандле нет
   themeCSSVariables (0 вхождений), значит остаётся переопределение CSS: mermaid пишет
   `#strata-mermaid-N .marker { ... !important }`, а его inject-стиль идёт позже <link>,
   поэтому слой начинается с #viewer (специфичность по id) и берёт !important.
   Тоны и нормы сняты мерками glm/2026-12-02_session/docs-mmd-theme (file://). */
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-0"] { --mmd-hue: #e879f9; --mmd-hue-strong: #c026d3; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-1"] { --mmd-hue: #2dd4bf; --mmd-hue-strong: #0d9488; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-2"] { --mmd-hue: #fb923c; --mmd-hue-strong: #ea580c; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-3"] { --mmd-hue: #22d3ee; --mmd-hue-strong: #0891b2; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-4"] { --mmd-hue: #4ade80; --mmd-hue-strong: #16a34a; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-5"] { --mmd-hue: #a78bfa; --mmd-hue-strong: #7c3aed; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-6"] { --mmd-hue: #f87171; --mmd-hue-strong: #dc2626; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-7"] { --mmd-hue: #facc15; --mmd-hue-strong: #a16207; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-8"] { --mmd-hue: #818cf8; --mmd-hue-strong: #4f46e5; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-9"] { --mmd-hue: #a3e635; --mmd-hue-strong: #65a30d; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-10"] { --mmd-hue: #38bdf8; --mmd-hue-strong: #0284c7; --mmd-hue-stroke: var(--mmd-hue-strong); }
#viewer svg[id^="strata-mermaid-"] [data-color-id="color-11"] { --mmd-hue: #fb7185; --mmd-hue-strong: #e11d48; --mmd-hue-stroke: var(--mmd-hue-strong); }

/* Контур окрашенного узла/кластера: тон берётся из темы элемента, поэтому правило
   однократно и для светлой, и для тёмной темы. 400-й тон годен на тёмном (5,98-11,83:1
   против --code), 600-700-й - на белом. */
[data-theme="dark"] #viewer svg[id^="strata-mermaid-"] [data-color-id] { --mmd-hue-stroke: var(--mmd-hue); }
#viewer svg[id^="strata-mermaid-"] :is([data-color-id], [data-color-id] :is(rect, circle, ellipse, polygon, path)) {
  stroke: var(--mmd-hue-stroke) !important;
}

/* Тёмная тема: чернила становятся светлыми, поверхности узлов и кластеров - тёмными. */
[data-theme="dark"] #viewer svg[id^="strata-mermaid-"] { fill: var(--fg) !important; }
[data-theme="dark"] #viewer svg[id^="strata-mermaid-"] :is(text, tspan, span, div, p, .nodeLabel, .edgeLabel, .label, .error-text) {
  fill: var(--fg) !important;
  color: var(--fg) !important;
}
[data-theme="dark"] #viewer svg[id^="strata-mermaid-"] :is(.node, .cluster, .classGroup, .entityBox, .actor, .note) :is(rect, circle, ellipse, polygon, path):not([fill="none"]):not([fill="transparent"]) {
  fill: var(--code) !important;
}
/* Подложка подписи узла в look:"neo" - path с fill="none": атрибут отсекает его
   предыдущим правилом, а CSS mermaid всё равно даёт ему тон, поэтому под светлыми
   чернилами остаётся светлая панель (r8: 112 подписей classDiagram, худшая 1,06:1). */
[data-theme="dark"] #viewer svg[id^="strata-mermaid-"] :is(.label-container, .outer-path) path {
  fill: var(--code) !important;
}
/* Узел без тона иначе остаётся с границей #28253d, то есть 1,17:1 на --card. */
[data-theme="dark"] #viewer svg[id^="strata-mermaid-"] .node:not([data-color-id]) :is(rect, circle, ellipse, polygon, path):not([stroke="none"]) {
  stroke: var(--muted) !important;
}
/* Чёрные маркеры и связи: 1,21:1 на --bg; открытые наконечники (fill none/transparent) не заливаются. */
[data-theme="dark"] #viewer svg[id^="strata-mermaid-"] :is(.flowchart-link, .edgePath .path, .relation, .divider, .marker) {
  stroke: var(--muted) !important;
}
[data-theme="dark"] #viewer svg[id^="strata-mermaid-"] .marker path:not([fill="none"]):not([fill="transparent"]) {
  fill: var(--muted) !important;
}
/* Подложки подписей рёбер и заголовков классов: #cccccc/#ffffff при opacity .5 светлят тёмную тему. */
[data-theme="dark"] #viewer svg[id^="strata-mermaid-"] :is(.edgeLabel rect, .edgeLabel .label rect, .classLabel .box) {
  fill: var(--card) !important;
  opacity: 1 !important;
}
"""


def read():
    with open(TARGET, "rb") as fh:
        return fh.read()


def payload():
    return BLOCK.strip("\n").replace("\n", "\r\n").encode("utf-8") + b"\r\n"


def gates(raw):
    """Возвращает список нарушений; пустой список значит, что вставку делать можно."""
    text = raw.decode("utf-8")
    bad = []
    if text.count(ANCHOR) != 1:
        bad.append("якорь встречается %d раз(а), нужно ровно 1" % text.count(ANCHOR))
    if raw.count(b"\0"):
        bad.append("в файле есть NUL - grep считает его бинарным")
    if b"\r\n" not in raw:
        bad.append("ожидались CRLF-окончания")
    if text.count(MARK) > 1:
        bad.append("блок #87 уже вставлен более одного раза")
    return bad


SUBJECT = ':is(.label-container, .outer-path) path {'


def head_crlf():
    """HEAD-версия style.css в форме checkout: носитель базы, а не рабочее дерево."""
    proc = subprocess.run(["git", "show", "HEAD:style.css"],
                          cwd=os.path.dirname(TARGET), capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        raise SystemExit("git show HEAD:style.css не дал содержимого: "
                         + proc.stderr.decode("utf-8", "replace").strip())
    return proc.stdout.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def build():
    """Сборка = HEAD + BLOCK по тому же байтовому якорю, что и --apply."""
    raw = head_crlf()
    if raw.decode("utf-8").count(ANCHOR) != 1:
        raise SystemExit("якорь не найден ровно один раз в HEAD-версии - сборка невозможна")
    idx = raw.index(ANCHOR.encode("utf-8")) + len(ANCHOR.encode("utf-8"))
    return raw[:idx] + b"\r\n" + payload() + raw[idx:]


def stamp(name, blob):
    print("%-14s %6d Б  sha256 %s" % (name, len(blob), hashlib.sha256(blob).hexdigest()[:12]))


def verify(live):
    """Сверка живого файла со сборкой; при расхождении печатает только свои строки."""
    exp = build()
    stamp("сборка(HEAD)", exp)
    stamp("живой файл", live)
    if exp == live:
        print("СБОРКА: совпадает побайтово - в файле нет ничего кроме HEAD + блок #87")
        return True
    exp_lines = exp.decode("utf-8").splitlines()
    live_lines = set(live.decode("utf-8").splitlines())
    extra = [s for s in live_lines if s not in set(exp_lines)]
    missing = [s for s in exp_lines if s not in live_lines]
    print("СБОРКА: расхождение - строк только в живом: %d, только в сборке: %d"
          % (len(extra), len(missing)))
    for tag, rows in (("живой", extra), ("сборка", missing)):
        for line in rows[:8]:
            print("   только %s: %s" % (tag, line[:100]))
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--patch-r2", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not (args.check or args.apply or args.verify or args.patch_r2):
        print("нужен --check, --apply, --verify, --patch-r2 или --selftest")
        return 2

    raw = read()
    bad = gates(raw)
    if bad:
        for line in bad:
            print("ГЕЙТ:", line)
        return 1
    already = raw.decode("utf-8").count(MARK) == 1
    print("гейты: OK; блок #87 уже в файле:", already)
    print("размер до:", len(raw), "sha256 до:", hashlib.sha256(raw).hexdigest()[:12])
    same = verify(raw)
    if args.check or args.verify:
        return 0 if same or args.check else 1
    if args.patch_r2:
        return patch_r2(raw)
    if already:
        return 0
    idx = raw.index(ANCHOR.encode("utf-8")) + len(ANCHOR.encode("utf-8"))
    out = raw[:idx] + b"\r\n" + payload() + raw[idx:]
    with open(TARGET, "wb") as fh:
        fh.write(out)
    again = read()
    print("после:", len(again), "sha256 после:", hashlib.sha256(again).hexdigest()[:12])
    if gates(again) or again.decode("utf-8").count(MARK) != 1:
        print("ГЕЙТ: повторная проверка файла после записи не пройдена")
        return 1
    print("идемпотентность: блок уже присутствует ->", again.decode("utf-8").count(MARK) == 1)
    return 0


def r2_gates(text, exp):
    """Гейты доливки; пустой список значит, что сборкой из HEAD можно перезаписывать."""
    bad = []
    if text.count(MARK) != 1:
        bad.append("блок #87 не найден - --patch-r2 идёт только после --apply")
    if text.count(SUBJECT):
        bad.append("правило подложки уже в файле (%d) - долить нечего" % text.count(SUBJECT))
    if BLOCK.count(SUBJECT) != 1:
        bad.append("SCRIPT: правило подложки не входит в авторитетный блок ровно один раз")
    exp_set = set(exp.decode("utf-8").splitlines())
    extra = [s for s in text.splitlines() if s not in exp_set]
    if extra:
        bad.append("живой файл содержит %d строк вне сборки - перезапись затрёт чужое" % len(extra))
        for line in extra[:5]:
            print("   чужая строка:", line[:100])
    return bad


def patch_r2(live):
    """Долью правила подложки в файл, где блок #87 уже стоит: перезапись сборкой из HEAD."""
    exp = build()
    bad = gates(live) + r2_gates(live.decode("utf-8"), exp)
    if bad:
        for line in bad:
            print("ГЕЙТ:", line)
        return 1
    with open(TARGET, "wb") as fh:
        fh.write(exp)
    again = read()
    print("записано:", len(again), "sha256:", hashlib.sha256(again).hexdigest()[:12])
    ok = again == exp and not gates(again) and again.decode("utf-8").count(SUBJECT) == 1
    print("после записи: побайтовое равенство сборке + гейты + одно правило подложки ->", ok)
    return 0 if ok else 1


def selftest():
    """Мерка обязана краснеть на испорченном входе, иначе её зелёный ход ничего не значит."""
    ok = True
    good = read()
    if gates(good):
        print("FAIL: гейты краснеют на настоящем файле:", gates(good))
        ok = False
    # порча 1: якорь удалён
    broken = good.replace(ANCHOR.encode("utf-8"), b"")
    if not any("якорь" in x for x in gates(broken)):
        print("FAIL: удалённый якорь не пойман")
        ok = False
    # порча 2: двойная вставка блока. Fixture - сборка из HEAD, а не живой файл, иначе
    # проверка меняет смысл в зависимости от того, применён ли блок в рабочем дереве.
    single = build()
    if any("более одного" in x for x in gates(single)):
        print("FAIL: одиночный блок признан дублем")
        ok = False
    if not any("более одного" in x for x in gates(single + payload())):
        print("FAIL: двойной блок не пойман")
        ok = False
    # порча 3: NUL
    if not any("NUL" in x for x in gates(good + b"\0")):
        print("FAIL: NUL не пойман")
        ok = False
    # порча 4: гейты доливки - на собранном файле долить нечего, чужая строка запрещает запись
    exp = build()
    done = r2_gates(exp.decode("utf-8"), exp)
    if not any("долить нечего" in x for x in done):
        print("FAIL: уже долитое файл-состояние не поймано:", done)
        ok = False
    stray = exp.decode("utf-8") + "\r\n.zzz-probe { color: #010203; }\r\n"
    if not any("вне сборки" in x for x in r2_gates(stray, exp)):
        print("FAIL: чужая строка в живом файле не поймана")
        ok = False
    if any("вне сборки" in x for x in r2_gates(good.decode("utf-8"), exp)):
        print("FAIL: живой файл помечен как содержащий чужие строки")
        ok = False
    print("selftest:", "OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
