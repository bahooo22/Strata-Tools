import json
import pathlib
import re

LOC = pathlib.Path("C:/Projects/Strata-3060Ti/engine/terminal/serve/web/locales")
T = {
"en": ("ru_xtts - Russian (XTTS, slower)",
       "Speech: Kokoro-82M on the CPU speaks English, Spanish, French, Hindi, Italian, Japanese, Portuguese and Chinese quickly; Russian goes through XTTS-v2 (slower, its own environment)."),
"ru": ("ru_xtts — русский (XTTS, медленнее)",
       "Озвучка: Kokoro-82M на CPU быстро говорит по-английски, испански, французски, хинди, итальянски, японски, португальски и китайски; русский — через XTTS-v2 (медленнее, отдельное окружение)."),
"de": ("ru_xtts - Russisch (XTTS, langsamer)",
       "Sprache: Kokoro-82M auf der CPU spricht schnell Englisch, Spanisch, Französisch, Hindi, Italienisch, Japanisch, Portugiesisch und Chinesisch; Russisch läuft über XTTS-v2 (langsamer, eigene Umgebung)."),
"es": ("ru_xtts - ruso (XTTS, más lento)",
       "Voz: Kokoro-82M en la CPU habla rápido inglés, español, francés, hindi, italiano, japonés, portugués y chino; el ruso va por XTTS-v2 (más lento, entorno propio)."),
"fr": ("ru_xtts - russe (XTTS, plus lent)",
       "Voix : Kokoro-82M sur le CPU parle rapidement anglais, espagnol, français, hindi, italien, japonais, portugais et chinois ; le russe passe par XTTS-v2 (plus lent, environnement dédié)."),
"he": ("ru_xtts - רוסית (XTTS, איטי יותר)",
       "דיבור: Kokoro-82M על ה-CPU מדבר מהר אנגלית, ספרדית, צרפתית, הינדי, איטלקית, יפנית, פורטוגזית וסינית; רוסית עוברת דרך XTTS-v2 (איטי יותר, סביבה נפרדת)."),
"ja": ("ru_xtts - ロシア語（XTTS、低速）",
       "音声: CPU の Kokoro-82M は英語・スペイン語・フランス語・ヒンディー語・イタリア語・日本語・ポルトガル語・中国語を高速に話します。ロシア語は XTTS-v2 経由です（低速、専用環境）。"),
"ko": ("ru_xtts - 러시아어(XTTS, 느림)",
       "음성: CPU의 Kokoro-82M은 영어, 스페인어, 프랑스어, 힌디어, 이탈리아어, 일본어, 포르투갈어, 중국어를 빠르게 말합니다. 러시아어는 XTTS-v2를 통해 처리됩니다(느림, 전용 환경)."),
"pt": ("ru_xtts - russo (XTTS, mais lento)",
       "Fala: o Kokoro-82M na CPU fala rápido inglês, espanhol, francês, híndi, italiano, japonês, português e chinês; o russo passa pelo XTTS-v2 (mais lento, ambiente próprio)."),
"zh": ("ru_xtts - 俄语（XTTS，较慢）",
       "语音：CPU 上的 Kokoro-82M 可快速朗读英语、西班牙语、法语、印地语、意大利语、日语、葡萄牙语和中文；俄语通过 XTTS-v2（较慢，独立环境）。"),
}
for lang, (voice, hint) in T.items():
    p = LOC / f"{lang}.json"
    text = p.read_text(encoding="utf-8")
    text = re.sub(r'"tts\.hint": "(?:[^"\\]|\\.)*"', '"tts.hint": ' + json.dumps(hint, ensure_ascii=False), text, count=1)
    if '"tts.voiceRu"' not in text:
        head = text.rstrip()
        assert head.endswith("}")
        text = (head[:-1].rstrip() + ",\n  \"tts.voiceRu\": " + json.dumps(voice, ensure_ascii=False) + "\n}\n")
    json.loads(text)
    p.write_text(text, encoding="utf-8")
    print(lang, "ok")
