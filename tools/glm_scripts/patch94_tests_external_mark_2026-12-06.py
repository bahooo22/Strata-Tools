# -*- coding: utf-8 -*-
"""Правка четырёх тестовых модулей за раундом 46: отметка приватного скана больше не может
лежать на том же носителе, что и `--hashes-out`. Схема «копия отпечатков на отдельный файл
между прогонами» сохраняет смысл проверок (они про diskSha/objectId/mtime), но перестаёт
имитировать самоподпись.
"""
import pathlib

D = pathlib.Path('C:/Projects/Strata-3060Ti/docs/tests')
NOTE = ('    # r46: отметка скана на отдельном носителе: тот же файл, куда прогон пишет\n'
        '    # `--hashes-out`, считается самоподписью и отвергается гейтом `--adopt`.\n')
COPY = '%s(src.write_text(dst.read_text(encoding="utf-8"), encoding="utf-8", newline="\\n"))\n'

edits = [
    ('test_r39_adopt_disksha.py',
     [('    argv = ["--adopt", "--path", str(cat), "--out-root", str(cards),\n'
       '            "--scanned", str(hashes),\n',
       '    argv = ["--adopt", "--path", str(cat), "--out-root", str(cards),\n'
       '            "--scanned", str(mark),\n'),
      ('    ledger_out = tmp_path / "ledger-out.json"\n',
       '    ledger_out = tmp_path / "ledger-out.json"\n'
       '    mark = tmp_path / "scanned-external.txt"\n'),
      ('    rc = dj.main(argv + ["--dump-cards", str(cards)])\n'
       '    assert rc == 0, "дамп карточек обязан отдавать 0"\n'
       '    rc = dj.main(argv)\n',
       '    rc = dj.main(argv + ["--dump-cards", str(cards)])\n'
       '    assert rc == 0, "дамп карточек обязан отдавать 0"\n' + NOTE +
       '    mark.write_text(hashes.read_text(encoding="utf-8"), encoding="utf-8", newline="\\n")\n'
       '    rc = dj.main(argv)\n'),
      ('    led, hashes = box / "ledger-out.json", box / "hashes.txt"\n'
       '    argv = ["--adopt", "--path", str(target), "--out-root", str(box / "cards"), "--scanned",\n'
       '            str(hashes), "--sidecar", str(box / "process-index.js"), "--ledger-out", str(led),\n'
       '            "--hashes-out", str(hashes)]\n'
       '    assert dj.main(argv + ["--dump-cards", str(box / "cards")]) == 0, "дамп карточек обязан отдавать 0"\n'
       '    rc = dj.main(argv)\n',
       '    led, hashes = box / "ledger-out.json", box / "hashes.txt"\n'
       '    mark = box / "scanned-external.txt"\n'
       '    argv = ["--adopt", "--path", str(target), "--out-root", str(box / "cards"), "--scanned",\n'
       '            str(mark), "--sidecar", str(box / "process-index.js"), "--ledger-out", str(led),\n'
       '            "--hashes-out", str(hashes)]\n'
       '    assert dj.main(argv + ["--dump-cards", str(box / "cards")]) == 0, "дамп карточек обязан отдавать 0"\n'
       + NOTE +
       '    mark.write_text(hashes.read_text(encoding="utf-8"), encoding="utf-8", newline="\\n")\n'
       '    rc = dj.main(argv)\n')],
     4),
    ('test_r40_objectid_mtime.py',
     [('    cards, hashes = tmp_path / "cards", tmp_path / "hashes.txt"\n'
       '    return ["--adopt", "--path", str(cat), "--out-root", str(cards), "--scanned", str(hashes),\n',
       '    cards, hashes = tmp_path / "cards", tmp_path / "hashes.txt"\n'
       '    return ["--adopt", "--path", str(cat), "--out-root", str(cards), "--scanned",\n'
       '            str(tmp_path / "scanned-external.txt"),\n'),
      ('    rc = dj.main(argv + ["--dump-cards", str(tmp_path / "cards")])\n'
       '    assert rc == 0, "дамп карточек обязан отдавать 0"\n'
       '    rc = dj.main(argv)\n',
       '    rc = dj.main(argv + ["--dump-cards", str(tmp_path / "cards")])\n'
       '    assert rc == 0, "дамп карточек обязан отдавать 0"\n' + NOTE +
       '    src = tmp_path / "scanned-external.txt"\n'
       '    src.write_text((tmp_path / "hashes.txt").read_text(encoding="utf-8"),\n'
       '                   encoding="utf-8", newline="\\n")\n'
       '    rc = dj.main(argv)\n')],
     2),
    ('test_r41_nested_scope.py',
     [('    led, hashes = box / "ledger-out.json", box / "hashes.txt"\n'
       '    argv = ["--adopt", "--path", str(target), "--out-root", str(box / "cards"), "--scanned",\n'
       '            str(hashes), "--sidecar", str(box / "process-index.js"), "--ledger-out", str(led),\n'
       '            "--hashes-out", str(hashes)]\n'
       '    assert dj.main(argv + ["--dump-cards", str(box / "cards")]) == 0, "дамп карточек обязан отдавать 0"\n'
       '    rc = dj.main(argv)\n',
       '    led, hashes = box / "ledger-out.json", box / "hashes.txt"\n'
       '    mark = box / "scanned-external.txt"\n'
       '    argv = ["--adopt", "--path", str(target), "--out-root", str(box / "cards"), "--scanned",\n'
       '            str(mark), "--sidecar", str(box / "process-index.js"), "--ledger-out", str(led),\n'
       '            "--hashes-out", str(hashes)]\n'
       '    assert dj.main(argv + ["--dump-cards", str(box / "cards")]) == 0, "дамп карточек обязан отдавать 0"\n'
       + NOTE +
       '    mark.write_text(hashes.read_text(encoding="utf-8"), encoding="utf-8", newline="\\n")\n'
       '    rc = dj.main(argv)\n')],
     1),
]

for name, pairs, _n in edits:
    p = D / name
    s = p.read_text(encoding='utf-8')
    for old, new in pairs:
        c = s.count(old)
        if c != 1:
            print('ЯКОРЬ НЕ ОДИН в %s (%d): %r' % (name, c, old[:90]))
            raise SystemExit(2)
        s = s.replace(old, new)
    p.write_text(s, encoding='utf-8', newline='\n')
    print('%s: правок %d' % (name, len(pairs)))
