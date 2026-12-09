"""Вставляет menuLabel: "..." в последний аргумент атрибута [BotCommand] у всех 45 обработчиков.

Одноразовый кодоген фазы A1 ветки feature/botgate-reply-menu. Повторный запуск безопасен:
файл, где menuLabel уже есть, пропускается.

Запуск из корня репозитория:
    PYTHONIOENCODING=utf-8 python ../_work_with_llm/glm/scripts/add-menu-labels.py
    PYTHONIOENCODING=utf-8 python ../_work_with_llm/glm/scripts/add-menu-labels.py --dry-run
"""
import glob
import re
import sys

HANDLERS = "Tezam.Parser.TelegramBotGate/Tezam.Parser.TelegramBotGate.Web/Application/CommandHandlers/*.cs"

# Подпись кнопки = короткая русская фраза без иконки (иконку раздела добавляет рендер).
# Критерии: <= 22 символа (иначе кнопка разъезжается), уникальна в пределах панели,
# не совпадает с заголовком раздела, не начинается с буквы-слэша-цифры.
LABELS = {
    # General
    "/start": "Мой профиль",
    "/help": "Все команды",
    "/cancel": "Отмена",
    "/root_mode": "Root-режим",
    # Sources
    "/sources": "Список источников",
    "/add_source": "Добавить источник",
    "/update_source": "Обновить источник",
    "/delete_source": "Удалить источник",
    # Content
    "/content_add": "Отправить контент",
    # AI
    "/llm": "Провайдеры",
    "/llm_add": "Добавить провайдер",
    "/llm_remove": "Удалить провайдер",
    "/llm_default": "Провайдер по умолч.",
    "/llm_test": "Тест провайдера",
    "/prompts": "Промпты",
    "/prompt_add": "Добавить промпт",
    "/prompt_edit": "Редактировать промпт",
    "/prompt_remove": "Удалить промпт",
    "/prompt_default": "Промпт по умолч.",
    # Publishing
    "/channels": "Каналы",
    "/channel_add": "Добавить канал",
    "/channel_remove": "Удалить канал",
    "/channel_test": "Тест канала",
    "/subscribe": "Подписаться",
    "/unsubscribe": "Отписаться",
    # Workflow
    "/workflow": "Шаблоны Workflow",
    "/tasks": "Задачи пайплайна",
    "/pipeline": "Статус пайплайна",
    "/pipeline_test": "Тест пайплайна",
    "/add_workflow": "Добавить задание",
    # Moderation
    "/approve": "Одобрить",
    "/reject": "Отклонить",
    # Users
    "/users": "Список пользователей",
    "/add_user": "Добавить пользователя",
    "/set_role": "Установить роль",
    "/assign_role": "Назначить роль",
    "/roles": "Список ролей",
    # System
    "/status": "Статус сервисов",
    "/stats": "Статистика",
    "/flow": "Поток событий",
    # Developers
    "/add_admin": "Назначить админом",
    "/edit_command": "Редактор команд",
    "/edit_command_access": "Роль команды",
    "/sign_off": "Подтвердить удаление",
    "/test_command": "Тест команды",
}


def balanced_end(text, open_index):
    """Индекс закрывающей скобки для '(' на позиции open_index (кавычки учитываются)."""
    depth = 0
    quote = False
    i = open_index
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                quote = False
        elif ch == '"':
            quote = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("несбалансированные скобки")


def trigger_of(body):
    match = re.search(r'trigger:\s*"([^"]+)"', body) or re.match(r'\s*"([^"]+)"', body)
    return match.group(1) if match else None


def main():
    dry = "--dry-run" in sys.argv
    files = sorted(glob.glob(HANDLERS))
    done, skipped, problems = [], [], []

    for path in [p.replace("\\", "/") for p in files]:
        source = open(path, encoding="utf-8").read()
        newline = "\r\n" if "\r\n" in source else "\n"
        out = source
        for match in reversed(list(re.finditer(r"\[BotCommand\(", out))):
            line_start = out.rfind("\n", 0, match.start()) + 1
            if out[line_start:match.start()].lstrip().startswith("///"):
                continue  # пример в XML-документации
            close = balanced_end(out, match.end() - 1)
            body = out[match.end():close]
            trigger = trigger_of(body)
            if trigger is None:
                problems.append(f"{path}: не найден trigger")
                continue
            if "menuLabel" in body:
                skipped.append(trigger)
                continue
            if trigger not in LABELS:
                problems.append(f"{path}: нет подписи для {trigger}")
                continue
            insert = f",{newline}    menuLabel: \"{LABELS[trigger]}\"" + ")"
            out = out[:close] + insert + out[close + 1:]
            done.append(trigger)
        if out != source and not dry:
            open(path, "w", encoding="utf-8", newline="").write(out)

    print(f"добавлено menuLabel: {len(done)}  уже было: {len(skipped)}")
    for problem in problems:
        print("!", problem)
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
