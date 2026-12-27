import json
import pathlib

LOC = pathlib.Path("C:/Projects/Strata-3060Ti/engine/terminal/serve/web/locales")
T = {
"en": {"video.promptIdeas": "Prompt ideas (from the model cards)",
       "images.promptIdeas": "Prompt ideas (from the model cards)"},
"ru": {"video.promptIdeas": "Промпт-идеи (из карточек моделей)",
       "images.promptIdeas": "Промпт-идеи (из карточек моделей)"},
"de": {"video.promptIdeas": "Prompt-Ideen (aus den Modellkarten)",
       "images.promptIdeas": "Prompt-Ideen (aus den Modellkarten)"},
"es": {"video.promptIdeas": "Ideas de prompt (de las tarjetas de los modelos)",
       "images.promptIdeas": "Ideas de prompt (de las tarjetas de los modelos)"},
"fr": {"video.promptIdeas": "Idées de prompt (issues des cartes des modèles)",
       "images.promptIdeas": "Idées de prompt (issues des cartes des modèles)"},
"he": {"video.promptIdeas": "רעיונות לפרומפט (מכרטיסי המודלים)",
       "images.promptIdeas": "רעיונות לפרומפט (מכרטיסי המודלים)"},
"ja": {"video.promptIdeas": "プロンプト例（モデルカードより）",
       "images.promptIdeas": "プロンプト例（モデルカードより）"},
"ko": {"video.promptIdeas": "프롬프트 아이디어(모델 카드에서)",
       "images.promptIdeas": "프롬프트 아이디어(모델 카드에서)"},
"pt": {"video.promptIdeas": "Ideias de prompt (das fichas dos modelos)",
       "images.promptIdeas": "Ideias de prompt (das fichas dos modelos)"},
"zh": {"video.promptIdeas": "提示词示例（来自模型卡片）",
       "images.promptIdeas": "提示词示例（来自模型卡片）"},
}
for lang, table in T.items():
    p = LOC / f"{lang}.json"
    text = p.read_text(encoding="utf-8")
    add = {k: v for k, v in table.items() if ('"%s"' % k) not in text}
    if not add:
        print(lang, "already")
        continue
    head = text.rstrip()
    assert head.endswith("}")
    lines = ",\n".join('  %s: %s' % (json.dumps(k, ensure_ascii=False), json.dumps(v, ensure_ascii=False))
                       for k, v in add.items())
    p.write_text(head[:-1].rstrip() + ",\n" + lines + "\n}\n", encoding="utf-8")
    json.loads(p.read_text(encoding="utf-8"))
    print(lang, "+%d" % len(add))
