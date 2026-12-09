"""Контроль: что делает санитайзер конвейера docs с дампом контекста .log.

Кормит split_chat_export.public_body тремя входами (приватный путь, тело
сообщения, секрет-строка) и печатает, что из трёх осталось в выходном тексте.
Только чтение кода docs; ничего не пишет в витрину.
"""

import importlib.util
import os
import sys

DOCS = os.environ.get("STRATA_DOCS", r"C:/Projects/Strata-3060Ti/docs")


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(DOCS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def main():
    sce = load("split_chat_export")
    cases = {
        "дамп permission-check": (
            '2026-11-22T23:24:22.416+03:00 INFO  debug.message [permission-check] context '
            'tool=Bash callId=c1 agentId=a1 context={"messages":[{"type":"user","content":'
            '"Удали файлы из E:\\eXample\private\\ и напиши пароль SECRETPASS123"}]}'
        ),
        "обычная строка лога": (
            '2026-11-03T02:56:21.398+03:00 INFO  [session=5bd64187] session.config.loaded '
            'project_root="C:\\Users\\eXample\\Documents\\Qoder\\2026-10-26\\3568a3e2"'
        ),
        "base64-вложение": "prefix " + "A" * 5000 + " suffix",
    }
    rc = 0
    for name, text in cases.items():
        out = sce.public_body(text)
        checks = {
            "приватный путь замаскирован": "[путь]" in out,
            "тело сообщения сохранено": "напиши пароль" in out,
            "секрет сохранён": "SECRETPASS123" in out,
            "base64 сохранён": "AAAA" in out,
        }
        print(f"{name}: было {len(text)} Б -> стало {len(out)} Б")
        for k, v in checks.items():
            print(f"   {k}: {'да' if v else 'нет'}")
        if "SECRETPASS123" in out or "напиши пароль" in out:
            rc = 1
    print("ВЕРДИКТ: " + ("санитайзер НЕ выносит тела/секреты (нужен редуктор на входе)"
                         if rc else "санитайзер выносит тела и секреты"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
