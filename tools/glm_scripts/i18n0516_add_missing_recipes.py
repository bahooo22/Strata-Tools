"""Добавляет недостающие рецепты в `dictionaries/anchor-recipes.json` (цикл 0.5.16).

Гейт `tools/test_anchor_hunt.py::test_every_active_manual_patch_has_a_recipe`
требует, чтобы у каждого активного ручного патча был рецепт: без него перенос на
следующий релиз начинается со слов «нет маркеров», и якорь ищут наугад.

    python -X utf8 work/session-2026-11-20/add_missing_recipes.py
"""
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools"))
import common  # noqa: E402

PATH = os.path.join(REPO, "dictionaries", "anchor-recipes.json")
data = common.load_json(PATH)
recipes = data["recipes"]
by_id = {r["id"]: r for r in recipes}


def insert_after(anchor_id, new):
    if new["id"] in by_id:
        print(f"  пропуск: {new['id']} уже есть")
        return
    i = next(k for k, r in enumerate(recipes) if r["id"] == anchor_id)
    recipes.insert(i + 1, new)
    by_id[new["id"]] = new
    print(f"  +{new['id']} после {anchor_id}")


for base in ("zh", "en"):
    src = by_id[f"byok_custom_context:{base}"]
    insert_after(f"byok_custom_context:{base}", {
        "id": f"byok_custom_context:{base}@main",
        "section": src["section"],
        "markers": list(src["markers"]),
        "near": list(src["near"]),
        "note": ("20.11 на 0.5.16: второй член того же рецепта — каталог i18next физически "
                 "дублирован в main-бандле, окно ±300 байт совпадает побайтово. Маркеры и near "
                 "взяты у базового рецепта: охотник обязан находить оба члена, а сузить `find` "
                 "литералом имени члена нельзя — оно устаревает каждый релиз")
    })

insert_after("main:lang_accept_ru", {
    "id": "main:data_dir_iface_en",
    "section": "main",
    "markers": ["async launchMigration(){await"],
    "near": ["interfaceLanguage"],
    "note": ("20.11 на 0.5.16 (этап 3, разбор белых списков по каналам): миграция "
             "дата-директории уходит в дочерний процесс, и там `ru` отвергает валидатор "
             "запроса, поэтому в вызов вставлен перевод `ru`->`en`. Маркер — имя метода "
             "`launchMigration` вместе с префиксом вызова: оно не минифицируется, а наш "
             "патч правит только аргумент `interfaceLanguage`, то есть маркер переживает "
             "собственный патч (1 вхождение в архиве, замер 20.11)")
})

common.save_json(PATH, data)
print("рецептов:", len(recipes))
