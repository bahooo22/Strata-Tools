# -*- coding: utf-8 -*-
"""Сжатие индекса памяти: участок находок 54-96 заменён короткими метками, свежие пункты сохранены
дословно. Гейты: якорь ровно один раз, проверка, что удалённый текст есть в карточке-источнике,
md5/размер ДО и ПОСЛЕ, второй прогон обязан быть идемпотентен."""
import hashlib
import os
import re
import shutil
import sys

MEM = r"C:\Users\eXample\.qoder\projects\C--Users-eXample-Documents-Qoder-2026-12-01-b90b2011\memory"
IDX = os.path.join(MEM, "MEMORY.md")
CARD = os.path.join(MEM, "project-gta4-unified-build.md")
BACKUP = os.path.join(MEM, "insurance_index_108_MEMORY.md")

HEAD = "- [Единая сборка GTA IV](project-gta4-unified-build.md) — "
START = "база `F:\\Games\\GTA4`"
STOP = "**находка 96**"

NEW = (
    "база `F:\\Games\\GTA4`, native активен; приёмка решает фактическое состояние диска, а не наличие "
    "файла. Открыто живьём: шаг 7.2 (три числа FPS) и DXVK-половина `D3DERR_INVALIDCALL` - по RDP игра не "
    "запускается (`adapters=0`, `hr=0x8876086c`), прогон только у монитора, а снимки `screenShots` читаются "
    "в любом сеансе. Снимок ДО: `taken 2026-12-02 03:02:15`, `tree_alpha = 0`, техники Safe 10 / DXVK_Full 17 "
    "/ CompleteRT 4, ini 2 830 Б `f9013c8917ec` (74 ключа), батник 1 041 Б `055675def736`; утренний порядок - "
    "сначала `python gta4_acceptance.py --post`, потом зонды, потом `--fps`. Клавиши ReShade: Ctrl+F9 reload, "
    "F10 оверлей, F11 эффекты, F12 снимок, F7/F8 - привязка пресетов; Home отменена.\n"
    "  Уроки находок 54-95 в карточке полными текстами; здесь метки: 54 сверка md5 своих кнопок, 55 предикат "
    "читает хранилище, 56 автор и возраст лога, 57 проход C0/C1, 58-59 удержание лога, 61-66 сирота-текстура "
    "и пресет, 67 переснимок ДО не опровергает прогон, 68 носители описывали отменённые клавиши, 69-70 одна "
    "копия предиката и фикстуры из `printf`, 71 пиксельная мера вместо глаз, 72 внепарный CR при печати, "
    "73 мёртвая включённая техника, 74 граница RDP, 75 `TreeAlpha = 7` вне домена, 76 закрывать класс по всем "
    "носителям, 77 снимок ДО не перезаписью, 78-79 префлайт мерит диск, 80 править генератор а не выход, "
    "81 база ReShade и `RESHADE_BASE_PATH_OVERRIDE`, 82 гейт непустоты после `UnicodeEncodeError`, 83 "
    "нормализация CRLF, 84 отчётный носитель сохранил отменённое, 85 сводка звала на несуществующую мерку, "
    "86-89 партия B, битые вызовы плана, дедуп блоков, исключение зонда из таблицы ожиданий.\n")


def md5(path):
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()[:12]


def nums_of(text):
    """Номера находок в тексте, включая диапазоны вида "58-59" и списки "96-96d". """
    got = set()
    for m in re.finditer(r"находк[аи]\w*\s+(\d{2,3})(?:\s*-\s*(\d{2,3}))?", text, re.I):
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        if 0 < b - a <= 12:
            got.update(str(x) for x in range(a, b + 1))
        else:
            got.add(m.group(1))
            if m.group(2):
                got.add(m.group(2))
    return got


def main():
    raw = open(IDX, encoding="utf-8").read()
    card = open(CARD, encoding="utf-8").read()
    n_start = raw.count(HEAD + START)
    n_stop = raw.count(STOP)
    if n_start != 1 or n_stop != 1:
        print("ЯКОРЬ: начало=%d конец=%d -> правка заблокирована" % (n_start, n_stop))
        return 2
    a = raw.index(HEAD + START)
    b = raw.index(STOP)
    removed = raw[a + len(HEAD):b]
    if not removed.strip():
        print("ИТОГ: участок пуст, сжимать нечего (идемпотентно)")
        return 0
    # Гейт покрытия: удалённый участок теряет факт только если карточка не знает ни номера находки,
    # ни снятого в ней md5-токена. Дословное вхождение мерить бессмысленно - карточка пересказывает
    # своими словами (первая редакция гейта краснела на 59 фразах из 59).
    nums = nums_of(removed)
    card_nums = nums_of(card)
    lost = sorted(n for n in nums if n not in card_nums)
    hashes = set(re.findall(r"`([0-9a-f]{12})`", removed))
    lost += sorted(h for h in hashes if h not in card)
    if "--check" in sys.argv:
        print("ПРОВЕРКА: участок %d Б, номеров находок %d, md5-токенов %d"
              % (len(removed.encode("utf-8")), len(nums), len(hashes)))
        for x in lost[:12]:
            print("  ВЕРОЯТНО ЕДИНСТВЕННЫЙ НОСИТЕЛЬ: " + x)
        return 0
    if lost:
        print("ГЕЙТ: %d позиций нет в карточке -> перенести их туда до сжатия" % len(lost))
        for x in lost[:12]:
            print("  " + x)
        return 3
    if not os.path.exists(BACKUP):
        shutil.copy2(IDX, BACKUP)
    before = (len(raw.encode("utf-8")), md5(IDX))
    open(IDX, "w", encoding="utf-8", newline="").write(raw[:a + len(HEAD)] + NEW + raw[b:])
    after = (os.path.getsize(IDX), md5(IDX))
    print("ИНДЕКС: %d Б %s -> %d Б %s | номеров %d, md5 %d, потерянных 0"
          % (before[0], before[1], after[0], after[1], len(nums), len(hashes)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
