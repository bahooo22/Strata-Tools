"""Драйвер живой приёмки фильтра вью «База знаний» (стенд, CDP :9333).

Переиспользует зонд `tools/live_views_measure.py` (`probe`/`node_exe`) и настоящий
ввод `glm/scripts/cdp_click_at.js`: по уроку 29.11 `MouseEvent("click")` по предкам
навигации вью не монтирует, а монтирует полный свип
`pointerdown → mousedown → pointerup → mouseup → click` по ≤6 предкам; панель
фильтра открывается только реальным вводом по координатам.

    python -X utf8 live_qmind_filter_2026-11-30.py --port 9333 nav
    python -X utf8 live_qmind_filter_2026-11-30.py --port 9333 mount "База знаний"
    python -X utf8 live_qmind_filter_2026-11-30.py --port 9333 dump
    python -X utf8 live_qmind_filter_2026-11-30.py --port 9333 open
    python -X utf8 live_qmind_filter_2026-11-30.py --port 9333 final
"""
import argparse
import json
import os
import subprocess
import sys

TOOLS = r"E:\eXample\Documents\Source\Github\Qoder_i18n\tools"
CLICK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cdp_click_at.js")
sys.path.insert(0, TOOLS)
import live_views_measure as L  # noqa: E402

MATCH = "workbenchScope"

NAV = (r'(function(){var out=[];var els=document.querySelectorAll("body *");'
       r'for(var i=0;i<els.length;i++){var e=els[i];if(e.children.length||!e.offsetParent)continue;'
       r'var t=(e.textContent||"").trim();if(!t)continue;var r=e.getBoundingClientRect();'
       r'if(r.width<1||r.height<1)continue;'
       r'out.push({t:t.slice(0,44),x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});}'
       r'return JSON.stringify(out.slice(0,400));})()')

# Монтирование: свип по ≤6 предкам ярлыка навигации (урок 29.11, пункт 1).
MOUNT = (r'(function(label){var els=document.querySelectorAll("body *");var hit=null;'
         r'for(var i=0;i<els.length;i++){var e=els[i];if(e.children.length)continue;'
         r'if((e.textContent||"").trim()===label){hit=e;break;}}'
         r'if(!hit)return "NO-LABEL";var path=[];var n=hit;'
         r'for(var k=0;k<6&&n;k++){["pointerdown","mousedown","pointerup","mouseup","click"]'
         r'.forEach(function(t){n.dispatchEvent(new MouseEvent(t,{bubbles:true,cancelable:true,view:window}));});'
         r'path.push(n.tagName+"."+String(n.className||"").slice(0,24));n=n.parentElement;}'
         r'return JSON.stringify(path);})("__LABEL__")')


# Листья смонтированной тени с координатами; STYLE/SCRIPT отсекает фильтр «нет детей + offsetParent».
SHADOW = (r'(function(){var hs=document.querySelectorAll("[id^=qoder-plugin-view-]");var res=[];'
          r'for(var i=0;i<hs.length;i++){var s=hs[i].shadowRoot;if(!s){res.push({id:hs[i].id,attached:false});continue;}'
          r'var els=s.querySelectorAll("*"),seen={},arr=[];'
          r'for(var j=0;j<els.length;j++){var e=els[j];if(e.children.length||!e.offsetParent)continue;'
          r'var t=(e.textContent||"").trim();if(!t||seen[t])continue;seen[t]=1;'
          r'var r=e.getBoundingClientRect();'
          r'arr.push({t:t.slice(0,64),tag:e.tagName,x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2),'
          r'aria:e.getAttribute("aria-label")||"",role:e.getAttribute("role")||""});}'
          r'res.push({id:hs[i].id,attached:true,leaves:arr});}return JSON.stringify(res);})()')

NEED = ["Создано мной", "Делятся со мной", "Рекомендуемые"]
FORBID = ["Created by me", "Shared with me", "Featured"]
# Триггер фильтра: BUTTON, в тексте которого лежит текущее значение (после патча — русское).
TRIGGER = (r'(function(){var h=document.querySelector("[id^=qoder-plugin-view-]");if(!h)return "NO-HOST";'
           r'var s=h.shadowRoot;if(!s)return "CLOSED";var els=s.querySelectorAll("button");var out=[];'
           r'for(var i=0;i<els.length;i++){var e=els[i];var t=(e.textContent||"").trim();'
           r'var r=e.getBoundingClientRect();if(r.width<1||r.height<1)continue;'
           r'out.push({t:t.slice(0,40),x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});}'
           r'return JSON.stringify(out);})()')
# Содержимое тени после открытия дропдауна: подписи могут уехать в портал воркбенча, поэтому
# меряем и тень, и весь документ.
PROBE_TEXT = (r'(function(){var k=["Created by me","Shared with me","Featured","Создано мной",'
              r'"Делятся со мной","Рекомендуемые","Все"];function idx(t){var o={};k.forEach(function(x){'
              r'o[x]=t.indexOf(x);});return o;}'
              r'var h=document.querySelector("[id^=qoder-plugin-view-]");'
              r'var sh=h&&h.shadowRoot?(h.shadowRoot.textContent||""):"";'
              r'var doc=document.body.innerText||"";'
              r'var menus=document.querySelectorAll("[role=menu],[role=listbox],[data-radix-popper-content-wrapper]");'
              r'var mm=[];for(var i=0;i<menus.length;i++){mm.push({role:menus[i].getAttribute("role")||"",'
              r'txt:(menus[i].textContent||"").trim().slice(0,120)});}'
              r'return JSON.stringify({host:h?h.id:null,shadowLen:sh.length,shadow:idx(sh),'
              r'doc:idx(doc),menus:mm});})()')


def run(port, expr, timeout):
    return L.probe(port, MATCH, expr, L.node_exe(None), timeout)


def parse(x):
    """`probe` уже разбирает JSON, а строку оставляет строкой — сводим к одному виду."""
    return x if isinstance(x, (dict, list)) else json.loads(x)


def click(port, x, y, timeout):
    """Настоящий ввод: панель фильтра открывается только им (урок 21.11).

    Зонд крутится тем же Electron-ом как node: ELECTRON_RUN_AS_NODE=1 обязано БЫТЬ
    в окружении дочернего процесса, иначе вместо зонда стартует второй экземпляр
    приложения и размонтирует живое вью.
    """
    r = subprocess.run([L.node_exe(None), CLICK, str(port), MATCH, str(x), str(y)],
                       capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                       env=dict(os.environ, ELECTRON_RUN_AS_NODE="1"))
    print("   ввод:", (r.stdout + r.stderr).strip()[:120] or f"rc={r.returncode}")
    return r.returncode


def show(port, data):
    rows = parse(data)
    for r in rows:
        if isinstance(r, dict) and "leaves" in r:
            print(f"  host={r.get('id','')[:40]} attached={r.get('attached')} leaves={len(r['leaves'])}")
            for l in r["leaves"]:
                print("    ", json.dumps(l, ensure_ascii=False)[:180])
            continue
        print("  ", json.dumps(r, ensure_ascii=False)[:180])
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9333)
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("mode", choices=["nav", "mount", "dump", "open", "flow", "final"])
    ap.add_argument("arg", nargs="?", default="База знаний")
    args = ap.parse_args()

    if args.mode == "nav":
        show(args.port, run(args.port, NAV, args.timeout))
    elif args.mode == "mount":
        print("свип:", run(args.port, MOUNT.replace('"__LABEL__"', json.dumps(args.arg, ensure_ascii=False)),
                           args.timeout))
        print("тень после свипа:")
        show(args.port, run(args.port, SHADOW, args.timeout))
    elif args.mode == "dump":
        show(args.port, run(args.port, SHADOW, args.timeout))
    elif args.mode == "open":
        for b in parse(run(args.port, TRIGGER, args.timeout)):
            if any(k in b["t"] for k in NEED + ["Все"]) and "input" not in b["t"].lower():
                print(f"клик в {b['x']},{b['y']} <- {b['t'][:40]!r}")
                click(args.port, b["x"], b["y"], args.timeout)
        print("после клика:", json.dumps(parse(run(args.port, PROBE_TEXT, args.timeout)),
                                        ensure_ascii=False, indent=1))
    elif args.mode == "flow":
        print("монтирование:", run(args.port, MOUNT.replace('"__LABEL__"',
                                                            json.dumps(args.arg, ensure_ascii=False)),
                                   args.timeout))
        print("до клика:", json.dumps(parse(run(args.port, PROBE_TEXT, args.timeout)),
                                      ensure_ascii=False))
        but = [b for b in parse(run(args.port, TRIGGER, args.timeout))
               if any(k in b["t"] for k in NEED + ["Все"])]
        if not but:
            print("ручка фильтра не найдена")
            return 1
        for b in but[:1]:
            print(f"клик в {b['x']},{b['y']} <- {b['t'][:40]!r}")
            click(args.port, b["x"], b["y"], args.timeout)
        print("после клика:", json.dumps(parse(run(args.port, PROBE_TEXT, args.timeout)),
                                         ensure_ascii=False, indent=1))
    else:
        hosts = parse(run(args.port, SHADOW, args.timeout))
        blob = "\n".join(l["t"] for h in hosts if h.get("attached") for l in h["leaves"])
        bad = L.check_lists(NEED, FORBID, blob)
        print(f"строок в тени: {len(blob.splitlines())}")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
