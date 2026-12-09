"""Сухие копии run-stock-llama-gpu.bat для A/B по кодировке/окончаниям (#267, 08.11).

Настоящий bat не запускается: он поднимает llama-сервер, а GPU занят прогоном очереди.
Поэтому из него собираются копии, где исполняемая часть заменена печатью раскрытых
переменных: мерка проверяет ровно то, что сломалось в живом журнале, — `%PY%`/`%GATE%`
раскрылись пустыми, а обрывки русских rem-строк cmd исполнял как команды ('ся', 'али',
'Tся', '-71' is not recognized).

    python mk_bat_variants_2026_11_08.py            # пишет E:/tmp/bat-ab2/*
    bash stage_bat_encoding_ab_2026_11_08.sh        # гоняет их способом очереди

Пять вариантов: UTF-8/LF (как файл на диске), UTF-8/CRLF, cp866/LF, cp866/CRLF, ASCII/CRLF
(русские rem вырезаны). Плюс контроль «пустой bat»: bat, где set-строк нет вовсе, чтобы
мера обязательно умела отличать «раскрылось» от «не раскрылось».
"""
from __future__ import annotations

import pathlib

SRC = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\scripts\run-stock-llama-gpu.bat")
OUT = pathlib.Path(r"E:\tmp\bat-ab2")

# Что считается исполняемой частью :point: от запуска мерки до конца файла.
MARK = '"%PY%" "%SP%"'


def strip_body(text: str) -> str:
    """Оставляет преамбулу и тело точки до запуска мерки; сам запуск — печать раскрытых переменных.

    Первая редакция резала текст partition-ом по подстроке, получая строку, обрубленную
    посередине `^`-продолжения: цикл pop() сносил тогда все строки, и сухая копия выходила
    в 94 байта без единого set. Мера в таком виде ничего не меряет, поэтому режем по
    целым строкам и проверяем размер результата.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    kept = []
    for line in lines:
        if MARK in line:
            break
        kept.append(line)
    if len(kept) == len(lines):
        raise SystemExit("метка не найдена ни в одной строке: bat переписан, мерку надо править")
    body = "\n".join(kept) + "\n"
    body += (
        "echo VARS PY=[%PY%] SP=[%SP%] GATE=[%GATE%] MAXT=[%MAXT%] TAG=[%TAG%] PORT=[%PORT%]\r\n"
        "echo FILEEXE=[%EXE%]\r\n"
        "exit /b 0\r\n"
    )
    if len(body) < 800:
        raise SystemExit(f"сухая копия вышла {len(body)} байт: преамбула потеряна, мере верить нельзя")
    return body.replace("%GATE% 24", "echo GATE_CALL: [%GATE%] 24")


def write(name: str, text: str, encoding: str, crlf: bool) -> None:
    data = text.replace("\r\n", "\n")
    if crlf:
        data = data.replace("\n", "\r\n")
    (OUT / name).write_bytes(data.encode(encoding, errors="replace"))


def de_cyrillic(text: str) -> str:
    out = []
    for line in text.splitlines():
        out.append("rem (ascii)" if any(ord(c) > 127 for c in line) else line)
    return "\n".join(out)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    text = SRC.read_text(encoding="utf-8")
    body = strip_body(text)
    write("v-utf8-lf.bat", body, "utf-8", False)
    write("v-utf8-crlf.bat", body, "utf-8", True)
    write("v-cp866-lf.bat", body, "cp866", False)
    write("v-cp866-crlf.bat", body, "cp866", True)
    write("v-ascii-crlf.bat", de_cyrillic(body), "ascii", True)
    write("v-empty-crlf.bat", de_cyrillic(body).replace("set \"", "rem set \""), "ascii", True)
    for p in sorted(OUT.glob("v-*.bat")):
        print("%-22s %5d байт" % (p.name, p.stat().st_size))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
