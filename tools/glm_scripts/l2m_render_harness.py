"""Собирает изолированный mermaid-стенд для RENDER_STATUS трека (workflow v3, гейты G1/G3).

Стенд = каталог с index.html, копией локального mermaid.min.js и снимком .mmd; единственный
<script src> идёт по относительному пути, поэтому пустой список сетевых запросов в браузере
доказывает офлайн, а не греп. SOURCE кладётся через json.dumps - метки диаграммы не переписываются.

Запуск: python -X utf8 l2m_render_harness.py --mmd ПУТЬ.mmd --out-dir КАТАЛОГ [--mermaid ПУТЬ]
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import sys

sys.stdout.reconfigure(encoding="utf-8")

TEMPLATE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><title>Mermaid render status</title></head>
<body>
<div id="target"></div>
<script src="mermaid.min.js"></script>
<script>
window.RENDER = {{ ok: false, error: null, svgLength: 0, nodes: 0, edges: 0 }};
var SOURCE = {source};
(async function () {{
  try {{
    mermaid.initialize({{ startOnLoad: false, securityLevel: "strict", logLevel: 5 }});
    var res = await mermaid.render("thesvg", SOURCE);
    document.getElementById("target").innerHTML = res.svg;
    var svg = document.querySelector("#target svg");
    window.RENDER = {{
      ok: true, error: null,
      svgLength: res.svg.length,
      nodes: svg ? svg.querySelectorAll(".node").length : 0,
      edges: svg ? svg.querySelectorAll(".edgePaths path, .flowchart-link").length : 0,
      title: svg ? (svg.getAttribute("aria-labelledby") || "") : ""
    }};
  }} catch (e) {{
    window.RENDER.error = String(e && e.message ? e.message : e);
  }}
}})();
</script>
</body></html>
"""


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mmd", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--mermaid", default=r"C:/Projects/Strata-3060Ti/docs/assets/mermaid.min.js")
    a = ap.parse_args()
    mmd = pathlib.Path(a.mmd)
    out = pathlib.Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    text = mmd.read_text(encoding="utf-8")
    (out / mmd.name).write_text(text, encoding="utf-8")
    (out / "index.html").write_text(TEMPLATE.format(source=json.dumps(text)), encoding="utf-8")
    shutil.copyfile(a.mermaid, out / "mermaid.min.js")
    print("стенд:", out.resolve().as_uri())
    for f in (mmd.name, "index.html", "mermaid.min.js"):
        p = out / f
        print("  %-16s %9d Б sha %s" % (f, p.stat().st_size, sha(p)[:12]))
    print("  sha256 .mmd:", sha(mmd))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
