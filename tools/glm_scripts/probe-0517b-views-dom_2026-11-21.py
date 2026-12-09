# -*- coding: utf-8 -*-
"""Разведка пятой поверхности внутри workbench-документа (только чтение).

Мерка `live_views_measure.py` ищет вью как отдельную page-цель с `surface=` в url.
На 0.5.17 вью так не появляются: после ручного открытия «Сайтов» и «Настроек индекса»
в `/json/list` добавляется page-цель с ПУСТЫМ url, а `Runtime.evaluate` на ней не
отвечает (отсюда `--probe-timeout` у зонда). Скрипт проверяет вторую возможность —
что вьё сидит iframe-ом внутри того же документа, — и печатает, что реально видно:
дескрипторы всех iframe/webview и сколько русских реплик словаря встречается
в доступном тексте.

Никаких действий: ни кликов, ни ввода, ни вызовов методов моста, кроме
`listAppPluginViews()` (чистое перечисление). Ни один запрос к модели не отправляется.
"""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import common  # noqa: E402
import live_views_measure as m  # noqa: E402

EXPR = r"""(function(){
  var out={lang:document.documentElement.lang,iframes:[],webviews:[],surfaces:[],texts:[]};
  var top=(document.body&&document.body.innerText||"");
  out.texts.push(["top",top.slice(0,400000)]);
  var fr=document.querySelectorAll("iframe");
  for(var i=0;i<fr.length;i++){
    var f=fr[i],d=null,txt="";
    try{d=f.contentDocument;}catch(e){}
    if(d&&d.body){txt=(d.body.innerText||"").slice(0,400000);}
    out.iframes.push({src:(f.src||"").slice(0,220),id:f.id||"",
                      cls:(f.className||"").slice(0,90),sameOrigin:!!d,len:txt.length,
                      iframeLang:d&&d.documentElement?d.documentElement.lang:null});
    if(txt) out.texts.push(["iframe#"+i,txt]);
  }
  var wv=document.querySelectorAll("webview");
  for(var j=0;j<wv.length;j++){out.webviews.push((wv[j].getAttribute("src")||"").slice(0,220));}
  var sf=document.querySelectorAll("[data-surface-id],[data-view-id],[data-plugin-id]");
  for(var k=0;k<sf.length;k++){
    var s=sf[k];
    out.surfaces.push([s.getAttribute("data-plugin-id")||"",s.getAttribute("data-view-id")||"",
                       s.getAttribute("data-surface-id")||""]);
  }
  return JSON.stringify(out);
})()"""


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9333
    exe = m.node_exe(None)
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as r:
        targets = json.load(r)
    pages = [t for t in targets if t.get("type") == "page"]
    print(f"page-целей: {len(pages)} (с пустым url: "
          f"{sum(1 for t in pages if not (t.get('url') or ''))})")

    wb = next((t for t in pages if "workbenchScope" in (t.get("url") or "")), None)
    if not wb:
        raise SystemExit("workbench-цели нет — стенд не поднялся?")
    doc = m.probe(port, wb["url"], EXPR, exe, timeout=int(os.environ.get("PROBE_TIMEOUT", "40")))
    with open(os.path.join(common.REPO, "work", "live-0517b-dom.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)

    print(f"lang верхнего документа: {doc['lang']}")
    print(f"iframe: {len(doc['iframes'])}, webview: {len(doc['webviews'])}, "
          f"атрибутных маркеров вью: {len(doc['surfaces'])}")
    for i in doc["iframes"]:
        print(f"  · src={i['src'][:110] or '—'} id={i['id'] or '—'} "
              f"one-origin={i['sameOrigin']} текста={i['len']} lang={i['iframeLang']}")
    for s in doc["surfaces"][:12]:
        print(f"  · маркер: plugin={s[0] or '—'} view={s[1] or '—'} surface={s[2] or '—'}")

    pairs = list(json.load(open(m.DICT, encoding="utf-8")).items())
    all_text = "\n".join(t[1] for t in doc["texts"])
    hits = [ru for en, ru in pairs if len(ru) >= 12 and ru in all_text]
    en_left = [en for en, ru in pairs if len(en) >= 12 and en in all_text]
    print(f"\nтекста доступно: {len(all_text)} симв.; русских реплик словаря: {len(hits)}, "
          f"английских оригиналов: {len(en_left)}")
    for ru in hits[:15]:
        print(f"    RU {ru!r}")
    for en in en_left[:15]:
        print(f"    EN {en!r}")
    return 0 if hits else 2


if __name__ == "__main__":
    sys.exit(main())
