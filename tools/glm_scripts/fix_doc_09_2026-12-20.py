"""Point fixes for docs/ru/09-scripts-and-scenes.md: single-line anchors and wording slips."""
import sys
from pathlib import Path

DOC = Path(r"E:\eXample\Documents\Source\Github\Fork\PhysX\UnhobbleX\docs\ru\09-scripts-and-scenes.md")

PAIRS = [
    ("tools/UnhobbleX/Scenes.cs:98-100", "tools/UnhobbleX/Scenes.cs:98"),
    ("scripts/test_release.py:17-24", "scripts/test_release.py:17"),
    ("scripts/test_release.py:11-13", "scripts/test_release.py:11"),
    ("scripts/mode_switch_test.cs:244-253", "scripts/mode_switch_test.cs:244"),
    ("release/source-files.txt:1-2", "release/source-files.txt:1"),
    ("tools/me_glass_asset.ps1:14-16", "tools/me_glass_asset.ps1:14"),
    ("tools/me_glass_asset.ps1:101-102", "tools/me_glass_asset.ps1:102"),
    ("tools/me_quick_launch.ps1:97-101", "tools/me_quick_launch.ps1:97"),
    ("tools/me_quick_launch.ps1:104-105", "tools/me_quick_launch.ps1:105"),
    ("tools/SceneDisplay.ps1:19-20", "tools/SceneDisplay.ps1:19"),
    ("tools/GamePaths.ps1:3-4", "tools/GamePaths.ps1:3"),
    ("scripts/build_shortcuts_test.bat:4-6", "scripts/build_shortcuts_test.bat:4"),
    ("tools/release.py:291-292", "tools/release.py:291"),
    ("tools/release.py:296-303", "tools/release.py:296"),
    ("tools/release.py:304-306", "tools/release.py:304"),
    ("tools/release.py:311-334", "tools/release.py:327"),
    ("tools/release.py:311-312", "tools/release.py:312"),
    ("tools/release.py:335-351", "tools/release.py:336"),
    ("tools/release.py:352-377", "tools/release.py:352"),
    ("(`tools/SceneDisplay.ps1:215` и соседние строки)", "(`tools/SceneDisplay.ps1:211`)"),
    ("`scripts/ME_TestMode3.ps1:16` и соседние\nстроки", "`scripts/ME_TestMode3.ps1:91`"),
    ("`scripts/Cryo_TestScene.ps1:12`", "`scripts/Cryo_TestScene.ps1:30`"),
    ("`scripts/Mafia2_TestMode3.ps1:114`", "`scripts/Mafia2_TestMode3.ps1:246`"),
    ("Последний走through", "Последний идёт через"),
    ("иloader под нейтральным именем", "и loader под нейтральным именем"),
    ("не должен copy устаревшую панель", "не должен подкладывать устаревшую панель"),
    ("иначе расойдётся", "иначе разойдётся"),
    ("не доезжает до\ncценариев самO", "не доезжает до сценариев само"),
    ("остальные маршрута", "остальные маршруты"),
    ("не поймана ничто, кроме", "не поймана ничем, кроме"),
    ("три строки по дваcroppа", "три строки, по два выреза"),
    ("символльные ссылки", "символьные ссылки"),
    ("|бинарь или архив|", "|бинарный файл или архив|"),
    ("Windows-_alternative data streams_", "служебные потоки данных в имени файла"),
    ("`prof.txt`-маркер", "маркер `par_prof.txt`"),
    ("`E3B0C442.`,\ntо есть хешу пустого файла", "SHA256 пустого файла (`scripts/ME_EnableEnhanced.ps1:75`)"),
    ("Первый: род `gpu` режима хука сворачивается в `off` ещё до диспетчера.",
     "Первый: род `gpu` режима хука сворачивается в `off` ещё до диспетчера\n(`scripts/FixPhysx_SceneLauncher.ps1:181`)."),
    ("Сценарий проверяет схему, род и ограничение на число сегментов (не больше 256)",
     "Сценарий проверяет схему, род и ограничение на число сегментов (не больше 256) в\n`scripts/Metro_TestScene.ps1:319`"),
    ("StopAfterPresentSeconds читает кольцо таймстемпов",
     "Параметр `StopAfterPresentSeconds` (`scripts/ArkhamCity_Benchmark.ps1:42`) опирается на кольцо таймстемпов"),
    ("кадр снимается `PrintWindow` в thumb 64 на 36",
     "кадр снимается `PrintWindow` (`scripts/ArkhamCity_Benchmark.ps1:293`) в thumb 64 на 36"),
    ("Рядом с исполняемым файлом игры пишется",
     "Рядом с исполняемым файлом игры пишется (`scripts/BL2_StressScene.ps1:269`)"),
    ("Проверяется и обратным чтением", "Проверяется обратным чтением"),
    ("Маркер прогона\n`unhobblex_scene_run.txt` намеренно не резервируется",
     "Маркер прогона `unhobblex_scene_run.txt` (`tools/SceneDisplay.ps1:214`) игра создаёт сама\n(`tools/SceneDisplay.ps1:243`), он намеренно не резервируется"),
    ("Контракт `tools/release.py`", "Конвейер `tools/release.py`"),
    ("ключ-значение, где плоский тейк задан строками `s` и `e`",
     "ключ-значение, где плоский тейк задан строками `s` и `e` (`scripts/BL2_StressScene.ps1:184`)"),
    ("`performance.csv` Mafia II читает счётчик кадров по захардкоженному смещению `0x1404`",
     "`performance.csv` Mafia II читает счётчик кадров по захардкоженному смещению `0x1404` (`scripts/Mafia2_TestMode3.ps1:247`)"),
    ("Комментарий про «12 быстрее восьми примерно на 6 процентов»",
     "Комментарий про «12 measured about 6% faster than 8» (`scripts/Cryo_TestScene.ps1:17` не подкреплён журналом)"),
]


def main():
    text = DOC.read_text(encoding="utf-8")
    missing = []
    for old, new in PAIRS:
        if old in text:
            text = text.replace(old, new)
        else:
            missing.append(old)
    DOC.write_text(text, encoding="utf-8", newline="\n")
    for item in missing:
        print("NO-HIT: " + item.replace("\n", "\\n"))
    print("done; remaining ranges:")
    import re
    for m in sorted(set(re.findall(r"`([\w./-]+\.\w+):(\d+-\d+)`", text))):
        print("  " + m[0] + ":" + m[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
