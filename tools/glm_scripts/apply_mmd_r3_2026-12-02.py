"""Якорный апликатор раунда 3 для читалки mermaid (DOC-MMD-VIEW).

Режимы:
  --check    : каждый якорь встречается ровно один раз, правки не пишутся;
  --apply    : применить правки к целевым файлам;
  --selftest : испортить якорь в копии и убедиться, что проверка краснеет.

Цель по умолчанию — копия в tmp/doc-mmd-r3; канон (--target) не трогаем без явного вызова.
"""
import argparse
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = "C:/Projects/Strata-3060Ti/tmp/doc-mmd-r3"

RELEASE = """  let fullscreenViewer = null;
  let fullscreenOverflow = "";
  let fullscreenScrollY = 0;
  let fullscreenBlocked = false;

  /* Д3: база блокировки — не снимок стиля, а факт «мы заблокировали». Если фон уже hidden от
     протёкшего предыдущего входа, базой становится пустая строка, иначе выход возвращает hidden
     и страница остаётся нескроллируемой до перезагрузки вкладки. Освобождение идемпотентно, потому
     что вызывается и из выхода, и из всех путей закрытия читалки. */
  function releaseViewerScroll() {
    if (!fullscreenBlocked) return;
    document.body.style.overflow = fullscreenOverflow;
    fullscreenBlocked = false;
    fullscreenViewer = null;
  }
"""

EDITS = [
    ("app.js", """  let fullscreenViewer = null;
  let fullscreenOverflow = "";
  let fullscreenScrollY = 0;
""", RELEASE),
    ("app.js", """      fullscreenOverflow = document.body.style.overflow;
      fullscreenScrollY = scrollBeforeToggle;
      document.body.style.overflow = "hidden";
""", """      fullscreenOverflow = document.body.style.overflow === "hidden" ? "" : document.body.style.overflow;
      fullscreenScrollY = scrollBeforeToggle;
      document.body.style.overflow = "hidden";
      fullscreenBlocked = true;
"""),
    ("app.js", """      document.body.style.overflow = fullscreenOverflow;
      box.removeAttribute("role");
""", """      releaseViewerScroll();
      box.removeAttribute("role");
"""),
    ("app.js", """  function render() {
    if (chartController) {
""", """  function render() {
    /* Д3: перерисовка выбрасывает узел оверлея вместе с кнопкой выхода, поэтому блокировка фона
       снимается здесь — иначе протёкший hidden переживает смену маршрута, клик по чипу темы внутри
       оверлея и повторный viewerFor. */
    releaseViewerScroll();
    if (chartController) {
"""),
    ("app.js", """        const pre = el("pre", "mermaid-source");
        pre.append(el("code", null, source));
        box.append(pre);
""", """        const pre = el("pre", "mermaid-fallback");
        pre.append(el("code", null, source));
        box.append(pre);
"""),
    ("app.js", """  // Д2: исходник mermaid тем же текстом, который отдаётся в renderMermaid, — ровно один узел.
""", """  /* Д3: исходник mermaid — тот же текст, что отдаётся в renderMermaid. Аварийный показ назван
     другим классом (mermaid-fallback), чтобы этот querySelector находил ровно свой узел. */
"""),
    ("app.js", """      /* Д1-б: и SVG, и запасной pre.mermaid-source вставляются в очереди mermaidQueue —
""", """      /* Д1-б: и SVG, и запасной pre.mermaid-fallback вставляются в очереди mermaidQueue —
"""),
    ("app.js", """    const pinViewerTop = Boolean(state.doc) && state.doc !== openedByClick;
""", """    /* Д3: метка клика живёт ровно до следующего адресного входа: без сброса pin остаётся
       "visible" от прошлой карточки, и читалка встаёт на сотни пикселей ниже верха вьюпорта.
       Сброс нужен и когда читалка закрыта: возврат по адресу к тому же документу иначе
       находит флаг равным себе и снова рисует pin="visible". */
    if (openedByClick && (!state.doc || state.doc !== openedByClick)) openedByClick = null;
    const pinViewerTop = Boolean(state.doc) && state.doc !== openedByClick;
"""),
    ("style.css", """.mermaid-source { margin: 0; padding: 12px; background: var(--code); overflow: auto; }
.mermaid-source code { font: 12.5px/1.5 var(--mono); white-space: pre; }
""", """.mermaid-source, .mermaid-fallback { margin: 0; padding: 12px; background: var(--code); overflow: auto; }
.mermaid-source code, .mermaid-fallback code { font: 12.5px/1.5 var(--mono); white-space: pre; }
"""),
]


def check(target):
    bad = []
    for rel, old, new in EDITS:
        text = open(os.path.join(target, rel), encoding="utf-8").read()
        applied = text.count(new.rstrip("\n")) if new.rstrip("\n") in text else 0
        hits = text.count(old)
        if hits == 1:
            print("OK  %s: якорь уникален (%d), правка не применена" % (rel, hits))
        elif hits == 0 and applied:
            print("SKIP %s: правка уже в файле" % rel)
        else:
            print("BAD %s: якорей %d, ожидается 1" % (rel, hits))
            bad.append(rel)
    return not bad


def apply_(target):
    for rel, old, new in EDITS:
        path = os.path.join(target, rel)
        text = open(path, encoding="utf-8").read()
        if new.rstrip("\n") in text:
            print("пропущено (уже применено):", rel)
            continue
        if text.count(old) != 1:
            raise SystemExit("якорь не уникален в %s: %d" % (rel, text.count(old)))
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text.replace(old, new))
        print("применено:", rel)


def selftest(target):
    """Контроль непустоты меры: в sabotaged-копии проверка обязана покраснеть."""
    import shutil
    import tempfile
    d = tempfile.mkdtemp(prefix="mmdr3selftest")
    try:
        for rel in ("app.js", "style.css"):
            shutil.copy2(os.path.join(target, rel), os.path.join(d, rel))
        path = os.path.join(d, "app.js")
        text = open(path, encoding="utf-8").read()
        broken = text.replace("const pinViewerTop = Boolean(state.doc)",
                              "const pinViewerTop = Boolean (state.doc)")
        if broken == text:
            print("SELFTEST BAD: подмена не сработала — якорь другой")
            return 1
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(broken)
        clean = check(target)
        dirty = check(d)
        print("SELFTEST: чистая копия check=%s, sabotaged check=%s (нужно True/False)" % (clean, dirty))
        return 0 if (clean and not dirty) else 1
    finally:
        shutil.rmtree(d, ignore_errors=True)


ap = argparse.ArgumentParser()
ap.add_argument("--target", default=ROOT)
ap.add_argument("--mode", choices=["check", "apply", "selftest"], default="check")
args = ap.parse_args()
if args.mode == "check":
    sys.exit(0 if check(args.target) else 1)
if args.mode == "apply":
    apply_(args.target)
    sys.exit(0)
sys.exit(selftest(args.target))
