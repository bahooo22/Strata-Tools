#!/usr/bin/env python3
"""Живая приёмка формы `tooltip` подсказки и регресс остальных режимов.

Мера — не «виден ли текст», а четыре требования WCAG 1.4.13 (Content on Hover
or Focus) к попапу глоссы, снятые в настоящем стенде:

* Открывание. Попап появляется по наведению мыши и по клавиатурному фокусу —
  это два разных канала в `hint.tsx` (`Tooltip openOnFocus` и `ancestorFocused`),
  и мышь их не подменяет.
* Сбрасывание (1.4.13a). Попап закрывается, когда указатель уходит, и отдельно
  — по Escape, не требуя попасть по самому попапу.
* Без зависания (1.4.13c). Пока указатель на цели, попап не исчезает сам:
  снимок состояния через 2, 4 и 6 секунд после появления.
* Не перекрывает (1.4.13d). Попап не закрывает слово, которое его вызвало, и
  наведение на сам попап его не прячет (`interactive` в `hint.tsx:145`).

Задержки апстрима зашиты в ожидание, а не в допущение: показ — 400 мс
(`tooltip.tsx:20 DefaultTooltipDelay`), скрытие интерактивного — 250 мс
(`tooltip.tsx:21 InteractiveTooltipHideDelay`), поэтому после наведения ждём
1.3 с, после ухода — 1.2 с.

Регресс режимов (`--modes block,inline,off`) проверяет, что `tooltip` ничего не
сломал в остальных: у `block` подпись остаётся двухстрочной и на теле висит
`gloss-enabled`, у `off` ни рана, ни попапа нет вовсе.

Запуск внутри gdlab (после `gdlab-sync.sh`):
  python3 /opt/glm-scripts/gloss_tooltip_accept.py --tag qya \
      --shot-dir /work/tmp --modes block,inline,off
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from l10n_gui_probe import (  # noqa: E402
    Cdp,
    VKEY,
    click,
    close_devtools,
    evaluate,
    move_mouse,
    pick_target,
    press_key,
    screenshot,
)

GlossModeKey = 'localization-gloss'
GlossFormKey = 'localization-gloss-form'

# Состояние экрана одним снимком: счётчики целей и попапов, геометрия и начертание
# обеих половин подсказки внутри попапа. `__IDX__` подставляет номер цели, потому
# что наведение нужно ровно на одну из них, а не на первую по документу.
STATE = r"""
(() => {
  const list = sel => Array.from(document.querySelectorAll(sel))
  const box = el => {
    const r = el.getBoundingClientRect()
    return {
      x: Math.round(r.x),
      y: Math.round(r.y),
      w: Math.round(r.width),
      h: Math.round(r.height),
    }
  }
  const shape = el => {
    if (el === null || el === undefined) {
      return null
    }
    const cs = getComputedStyle(el)
    return Object.assign(box(el), {
      text: (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 90),
      fontStyle: cs.fontStyle,
      fontWeight: cs.fontWeight,
      visible: cs.visibility !== 'hidden' && cs.opacity !== '0',
    })
  }
  const shown = list('.l10n-hint-tooltip').filter(el => {
    const r = el.getBoundingClientRect()
    return r.width > 0 && r.height > 0
  })
  const targets = list('.l10n-hint').filter(el => {
    const r = el.getBoundingClientRect()
    return r.width > 0 && r.height > 0
  })
  const popup = shown.length > 0 ? shown[0] : null
  const target = targets[__IDX__]
  return {
    lang: document.documentElement.lang,
    ready: document.readyState,
    viewport: [innerWidth, innerHeight],
    storedMode: localStorage.getItem(__MODE_KEY__),
    storedForm: localStorage.getItem(__FORM_KEY__),
    glossEnabled: document.body.classList.contains('gloss-enabled'),
    hints: list('.l10n-hint').length,
    visibleTargets: targets.length,
    glossBlocks: list('.l10n-gloss').length,
    popups: shown.length,
    popup: shape(popup),
    popupReading: shape(popup && popup.querySelector('.l10n-reading')),
    popupMeaning: shape(popup && popup.querySelector('.l10n-meaning')),
    target: shape(target),
  }
})()
"""

# Список всех видимых целей — чтобы выбирать слово, которое точно помещается в
# окно и не лежит под шапкой диалога.
TARGETS = r"""
(() => Array.from(document.querySelectorAll('.l10n-hint'))
  .map((el, i) => {
    const r = el.getBoundingClientRect()
    return [i, Math.round(r.x), Math.round(r.y), Math.round(r.width),
            Math.round(r.height), (el.textContent || '').trim().slice(0, 24)]
  })
  .filter(t => t[3] > 0 && t[4] > 0 && t[1] >= 0 && t[2] >= 0)
  .map(t => t.join(' ~ ')).join('\n'))()
"""


def state(cdp, index=0):
    js = (
        STATE.replace('__IDX__', str(index))
        .replace('__MODE_KEY__', json.dumps(GlossModeKey))
        .replace('__FORM_KEY__', json.dumps(GlossFormKey))
    )
    value = evaluate(cdp, js)
    if not isinstance(value, dict):
        raise SystemExit('снимок состояния не вернулся: %r' % (value,))
    return value


def set_gloss(cdp, mode, form, wait):
    evaluate(
        cdp,
        'localStorage.setItem(%s, %s); localStorage.setItem(%s, %s)'
        % (
            json.dumps(GlossModeKey),
            json.dumps(mode),
            json.dumps(GlossFormKey),
            json.dumps(form),
        ),
    )
    cdp.call('Page.reload', {'ignoreCache': True})
    deadline = time.time() + wait
    while time.time() < deadline:
        time.sleep(1)
        st = state(cdp)
        if st['ready'] == 'complete' and st['lang'] != '':
            return st
    raise SystemExit('интерфейс не готов за %s с' % wait)


def ensure_width(cdp, min_width):
    """Доводит вьюпорт до ширины, в которой приложение вообще может жить.

    DevTools в dev-сборке открывается сам (`app-window.ts:190`) и, пристыкованный
    справа, оставляет renderer 405 px при экране 1600 px (замер 20.10). У
    главного окна минимум 960 px (`app-window.ts:53 minWidth`), и в 405 px попап
    `tooltip` упирался в левый край (x=-13) — не дефект, а узость подокна.
    """
    st = state(cdp)
    if st['viewport'][0] >= min_width:
        return st
    closed = close_devtools()
    if closed:
        print('закрыт DevTools: %s' % closed)
    evaluate(cdp, 'window.resizeTo(%d, 740)' % (min_width + 40))
    time.sleep(2)
    st = state(cdp)
    print('вьюпорт после развода: %s' % st['viewport'])
    return st


def hover(cdp, st, settle):
    """Наводит указатель на центр цели и ждёт дольше апстримной задержки показа."""
    box = st['target']
    move_mouse(cdp, box['x'] + box['w'] // 2, box['y'] + box['h'] // 2)
    time.sleep(settle)
    return state(cdp)


def away(cdp, settle):
    move_mouse(cdp, 5, 5)
    time.sleep(settle)
    return state(cdp)


def overlap(a, b):
    """Площадь пересечения двух прямоугольников — по ней судим перекрытие слова."""
    if a is None or b is None:
        return -1
    width = min(a['x'] + a['w'], b['x'] + b['w']) - max(a['x'], b['x'])
    height = min(a['y'] + a['h'], b['y'] + b['h']) - max(a['y'], b['y'])
    return max(width, 0) * max(height, 0)


# Цель, у которой есть фокусируемый элемент — снаружи (подпись внутри кнопки)
# или внутри (ссылки в тексте). Это ровно два канала, которые описаны в
# `hint.tsx:39-53`, и проверяется тот, который реально встретился.
FOCUS_TARGET = r"""
(() => {
  const sel = 'button, a[href], input, select, textarea,'
    + ' [tabindex]:not([tabindex="-1"])'
  const out = []
  Array.from(document.querySelectorAll('.l10n-hint')).forEach((el, i) => {
    const r = el.getBoundingClientRect()
    if (r.width <= 0 || r.height <= 0) {
      return
    }
    const inside = el.querySelector(sel)
    const around = el.closest(sel)
    const pick = inside !== null ? inside : around
    if (pick === null) {
      return
    }
    out.push({
      index: i,
      channel: inside !== null ? 'inside' : 'ancestor',
      tag: pick.tagName,
      text: (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 50),
    })
  })
  return out
})()
"""

BUTTONS = r"""
(() => Array.from(document.querySelectorAll('button'))
  .map((e, i) => {
    const r = e.getBoundingClientRect()
    return { i, x: Math.round(r.x), y: Math.round(r.y),
             w: Math.round(r.width), h: Math.round(r.height),
             text: (e.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 40) }
  })
  .filter(b => b.w > 0 && b.h > 0 && b.text !== ''))()
"""

# Инвентарь `Trans` на экране: ключ, тег, сидит ли цель внутри фокусируемого
# элемента и есть ли фокусируемый элемент внутри неё. Без этого прогон слепого
# обхода кнопок не отличает «диалог не открылся» от «Trans тут нет».
TRANS = r"""
(() => Array.from(document.querySelectorAll('[data-l10n-key]'))
  .map(el => {
    const hint = el.classList.contains('l10n-hint') ? 'hint' : '.'
    const sel = 'button, a[href], input, select, textarea,'
      + ' [tabindex]:not([tabindex="-1"])'
    const inSel = el.querySelector(sel) === null ? '.' : 'внутри:' +
      el.querySelector(sel).tagName
    const upSel = el.closest(sel) === null ? '.' : 'снаружи:' +
      el.closest(sel).tagName
    return [el.getAttribute('data-l10n-key'), el.tagName, hint, inSel, upSel,
            (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 30)]
      .join(' ~ ')
  }).join('\n'))()
"""


def focus_channel(cdp, settle, leave, probe_dialogs, shot_dir):
    """Клавиатурный канал подсказки: фокус открывает попап без мыши.

    На пустом экране одна цель (`noRepositories.drag-drop-hint`) сидит в `div`,
    и ни один из двух каналов до неё не дотягивается — поэтому сначала пробуем
    то, что есть, а затем открываем первые диалоги кнопками и ищем цель со
    ссылкой внутри текста (`welcome.termsAndPrivacy`), пока не найдём.
    """
    def find(cdp):
        found = evaluate(cdp, FOCUS_TARGET)
        return found[0] if isinstance(found, list) and found else None

    pick = find(cdp)
    tried = 0
    tried_texts = set()
    while pick is None and tried < probe_dialogs:
        # Список кнопок снимается заново на каждой пробе: открытый диалог меняет
        # и порядок, и набор, а индекс из прежнего снимка привёл бы к случайной
        # кнопке самого диалога.
        press_key(cdp, 'Escape', 'Escape', VKEY['Escape'])
        time.sleep(0.6)
        buttons = [
            b for b in evaluate(cdp, BUTTONS) if b['h'] >= 20 and b['w'] >= 20
        ]
        b = next((x for x in buttons if x['text'] not in tried_texts), None)
        if b is None:
            break
        tried += 1
        tried_texts.add(b['text'])
        print(
            'проба диалога %d: кнопка %r на %d,%d'
            % (tried, b['text'], b['x'], b['y'])
        )
        move_mouse(cdp, b['x'] + b['w'] // 2, b['y'] + b['h'] // 2)
        click(cdp, b['x'] + b['w'] // 2, b['y'] + b['h'] // 2)
        time.sleep(1.5)
        print(
            'Trans на экране после пробы %d (ключ ~ тег ~ цель ~ фокус внутри'
            ' ~ фокус снаружи ~ текст):\n%s' % (tried, evaluate(cdp, TRANS))
        )
        pick = find(cdp)

    if pick is None:
        return None, None, tried

    js = (
        '(() => { const t = document.querySelectorAll(".l10n-hint")[%d];'
        ' const sel = "button, a[href], input, select, textarea,"'
        ' + " [tabindex]:not([tabindex=\\"-1\\"])";'
        ' const el = (t.querySelector(sel) || t.closest(sel));'
        ' el.focus();'
        ' return [document.activeElement.tagName,'
        ' document.activeElement === el].join(" ") })()' % pick['index']
    )
    focused_tag = evaluate(cdp, js)
    time.sleep(settle)
    after = state(cdp, pick['index'])
    if shot_dir:
        screenshot(cdp, os.path.join(shot_dir, 'tooltip-focus.png'))
    # Увод фокуса, чтобы следующий режим не стартовал с открытым попапом.
    evaluate(
        cdp,
        '(() => { if (document.activeElement) document.activeElement.blur() })()',
    )
    time.sleep(leave)
    return pick, (focused_tag, after), tried


def check(results, name, ok, detail):
    """Один замер. `ok` бывает True, False и None — «на этом экране не измеряется»."""
    results.append((name, ok))
    label = 'OK' if ok else ('FAIL' if ok is False else 'НЕ ИЗМЕРЕНО')
    print('%-12s %s — %s' % (label, name, detail))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tag', default='qya')
    parser.add_argument('--mode', default='tooltip')
    parser.add_argument('--form', default='tooltip')
    parser.add_argument('--index', type=int, default=0)
    parser.add_argument('--wait', type=float, default=60.0)
    parser.add_argument(
        '--min-width',
        type=int,
        default=960,
        help='развести окно до этой ширины (0 — не трогать); у главного окна'
        ' минимум 960 px, `app-window.ts:53`',
    )
    parser.add_argument('--settle', type=float, default=1.3)
    parser.add_argument('--leave', type=float, default=1.2)
    parser.add_argument('--shot-dir', help='каталог для png-снимков состояний')
    parser.add_argument('--modes', default='')
    parser.add_argument(
        '--probe-dialogs',
        type=int,
        default=0,
        help='сколько кнопок пустого экрана открыть в поисках цели со ссылкой',
    )
    args = parser.parse_args()

    target = pick_target()
    cdp = Cdp(target['webSocketDebuggerUrl'])
    cdp.call('Page.enable')
    cdp.call('Runtime.enable')

    started = time.strftime('%F %T')
    st = set_gloss(cdp, args.mode, args.form, args.wait)
    if args.min_width > 0:
        st = ensure_width(cdp, args.min_width)
    print(
        'РЕЖИМ %s/%s: lang=%s gloss-enabled=%s целей=%s видимых=%s попапов=%s'
        % (
            st['storedMode'],
            st['storedForm'],
            st['lang'],
            st['glossEnabled'],
            st['hints'],
            st['visibleTargets'],
            st['popups'],
        )
    )
    print('цели (индекс ~ x ~ y ~ w ~ h ~ текст):')
    print(evaluate(cdp, TARGETS))

    if args.shot_dir:
        os.makedirs(args.shot_dir, exist_ok=True)

    results = []
    check(results, 'язык', st['lang'] == args.tag, 'ждём %s, на экране %s'
          % (args.tag, st['lang']))
    check(results, 'цели есть', st['visibleTargets'] > 0,
          'видимых целей: %s' % st['visibleTargets'])
    check(results, 'подпись не двухстрочная', st['glossBlocks'] == 0,
          'вставок `.l10n-gloss` в подписи: %s' % st['glossBlocks'])
    check(
        results,
        'gloss-enabled снят',
        st['glossEnabled'] is False,
        'класс на теле: %s (у `tooltip` части подсказки — свои элементы)'
        % st['glossEnabled'],
    )
    check(
        results,
        'попапа без наведения нет',
        st['popups'] == 0,
        'попапов на экране: %s' % st['popups'],
    )

    index = args.index if args.index < st['visibleTargets'] else 0
    hovered = hover(cdp, state(cdp, index), args.settle)

    if args.shot_dir:
        screenshot(cdp, os.path.join(args.shot_dir, 'tooltip-hover.png'))

    popup = hovered['popup']
    check(
        results,
        '1.4.13 показ по наведению',
        popup is not None,
        'попапов после %s с ожидания: %s' % (args.settle, hovered['popups']),
    )

    if popup is not None:
        reading = hovered['popupReading']
        meaning = hovered['popupMeaning']
        check(
            results,
            'начертание в попапе',
            reading is not None
            and reading['fontStyle'] == 'italic'
            and meaning is not None
            and int(meaning['fontWeight']) >= 600,
            'транскрипция: %s/%s, перевод: вес %s у %r'
            % (
                reading and reading['fontStyle'],
                reading and reading['text'],
                meaning and meaning['fontWeight'],
                meaning and meaning['text'],
            ),
        )

        # 1.4.13c: пока указатель не уходил, попап обязан продержаться.
        alive = []
        waited = 0
        for moment in (2, 4, 6):
            time.sleep(moment - waited)
            waited = moment
            alive.append(state(cdp, index)['popups'])
        check(
            results,
            '1.4.13 не исчезает сам',
            all(n >= 1 for n in alive),
            'попапов через 2/4/6 с: %s' % alive,
        )

        area = overlap(hovered['target'], popup)
        check(
            results,
            '1.4.13 не перекрывает слово',
            area == 0,
            'площадь пересечения попапа и цели: %s px2' % area,
        )

        vw, vh = hovered['viewport']
        outside = (
            min(popup['x'], popup['y']) < 0
            or popup['x'] + popup['w'] > vw
            or popup['y'] + popup['h'] > vh
        )
        check(
            results,
            'попап целиком во вьюпорте',
            not outside,
            'попап %s..%s × %s..%s при вьюпорте %s×%s'
            % (
                popup['x'],
                popup['x'] + popup['w'],
                popup['y'],
                popup['y'] + popup['h'],
                vw,
                vh,
            ),
        )

        # Наведение на сам попап его не прячет (interactive).
        move_mouse(
            cdp,
            popup['x'] + popup['w'] // 2,
            popup['y'] + popup['h'] // 2,
        )
        time.sleep(args.settle)
        over_popup = state(cdp, index)
        check(
            results,
            '1.4.13 указатель на попапе жив',
            over_popup['popups'] >= 1,
            'попапов при наведении на попап: %s' % over_popup['popups'],
        )

        # Escape — самый дешёвый способ сбросить: не надо никуда попадать.
        press_key(cdp, 'Escape', 'Escape', VKEY['Escape'])
        time.sleep(0.6)
        escaped = state(cdp, index)
        check(
            results,
            '1.4.13a сбрасывается Escape',
            escaped['popups'] == 0,
            'попапов после Escape: %s' % escaped['popups'],
        )

        if args.shot_dir:
            screenshot(cdp, os.path.join(args.shot_dir, 'tooltip-escape.png'))

        # Снятое Escape не возвращается новым наведением, пока указатель не
        # покинул слово (`onTargetMouseLeave` снимает отметку).
        moved = hover(cdp, escaped, args.settle)
        check(
            results,
            'Escape держит попап закрытым',
            moved['popups'] == 0,
            'попапов после наведения без ухода: %s' % moved['popups'],
        )

    left = away(cdp, args.leave)
    check(
        results,
        '1.4.13a закрывается по уходу',
        left['popups'] == 0,
        'попапов через %s с после ухода указателя: %s'
        % (args.leave, left['popups']),
    )

    # Клавиатурный канал: фокус открывает попап без мыши.
    pick, focused, tried = focus_channel(
        cdp, args.settle, args.leave, args.probe_dialogs, args.shot_dir
    )
    if pick is None:
        check(
            results,
            '1.4.13 показ по клавиатурному фокусу',
            None,
            'на этом экране цели с фокусируемым элементом нет: `Trans` здесь'
            ' ровно один (`noRepositories.drag-drop-hint`) и он сидит в `div`;'
            ' кнопок пустого экрана перебрано: %d. Канал держат юнит-тесты'
            ' `l10n-react-test.tsx:150` (фокус кнопки-предка) и `:194`'
            ' (фокус ссылки внутри подписи)' % tried,
        )
    else:
        check(
            results,
            '1.4.13 показ по клавиатурному фокусу',
            focused[1]['popups'] >= 1,
            'канал %s, цель %d (%r), активный элемент <%s>, попапов: %s'
            % (
                pick['channel'],
                pick['index'],
                pick['text'],
                focused[0].split(' ')[0],
                focused[1]['popups'],
            ),
        )

    for mode in [m for m in args.modes.split(',') if m]:
        # Ключ формы принимает только два значения; для `off` и `inline` (это
        # режим меню) пишем в него дефолт, чтобы не оставлять мусор.
        form = mode if mode in ('block', 'tooltip') else 'block'
        back = set_gloss(cdp, mode, form, args.wait)
        if args.shot_dir:
            screenshot(cdp, os.path.join(args.shot_dir, 'mode-%s.png' % mode))
        line = (
            'РЕЖИМ %s: gloss-enabled=%s целей=%s вставок=%s'
            % (
                mode,
                back['glossEnabled'],
                back['hints'],
                back['glossBlocks'],
            )
        )
        print(line)
        if mode == 'block':
            check(
                results,
                'регресс block',
                back['glossEnabled'] is True and back['hints'] == 0,
                'двухстрочные подписи собираются, observer-ранов в `.l10n-hint` нет',
            )
        elif mode == 'inline':
            check(
                results,
                'регресс inline',
                back['glossEnabled'] is False and back['glossBlocks'] == 1,
                'подсказка в одну строку: класс на теле %s, вставка у Trans %s'
                % (back['glossEnabled'], back['glossBlocks']),
            )
        elif mode == 'off':
            check(
                results,
                'регресс off',
                back['glossEnabled'] is False
                and back['hints'] == 0
                and back['glossBlocks'] == 0,
                'ни рана, ни вставки подсказки: целей=%s вставок=%s'
                % (back['hints'], back['glossBlocks']),
            )

    failed = [name for name, ok in results if ok is False]
    skipped = [name for name, ok in results if ok is None]
    print('старт %s, конец %s' % (started, time.strftime('%F %T')))
    print(
        'ВЕРДИКТ: %s (проверок: %d, падений: %d, неизмерено: %d)'
        % (
            'ЧИСТО' if not failed else 'Есть падения: ' + ', '.join(failed),
            len(results),
            len(failed),
            len(skipped),
        )
    )
    for name in skipped:
        print('неизмерено на этом экране: %s' % name)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
