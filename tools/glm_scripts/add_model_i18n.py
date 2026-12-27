import json
import pathlib

LOC = pathlib.Path("C:/Projects/Strata-3060Ti/engine/terminal/serve/web/locales")
EN_HELP = ("MiniMax-H3 Q4 = 4 steps, video with stereo sound, the fastest (default; works with the daemon). LTX-2.5 Q8 "
           "with the Q4 text encoder = higher picture quality, 8 steps, ~3 min. LTX Q8 + Q8 encoder = maximum text "
           "understanding, slower (swaps on 32 GiB RAM). LTX hires = a 320x192 draft upscaled x2 to 640x384, the "
           "sharpest, longest. LTX runs in its own process (DGL), the daemon option does not apply to it.")
T = {
"en": {"video.videoModel": "Video model", "video.videoModelHelp": EN_HELP,
       "video.modelApplied": "The model applies to the next clip"},
"ru": {"video.videoModel": "Видео-модель",
       "video.videoModelHelp": "MiniMax-H3 Q4 — 4 шага, видео со стерео-звуком, самая быстрая (дефолт; работает с демоном). LTX-2.5 Q8 с текстовым энкодером Q4 — выше качество картинки, 8 шагов, ~3 мин. LTX Q8 + энкодер Q8 — максимум понимания текста, медленнее (на 32 ГиБ RAM своп). LTX hires — набросок 320x192 с увеличением ×2 до 640x384, самый чёткий и долгий. LTX идёт своим процессом (DGL), опция демона к нему не относится.",
       "video.modelApplied": "Модель применится к следующему клипу"},
"de": {"video.videoModel": "Videomodell",
       "video.videoModelHelp": "MiniMax-H3 Q4 — 4 Schritte, Video mit Stereoton, am schnellsten (Standard; läuft mit dem Daemon). LTX-2.5 Q8 mit Q4-Textencoder — bessere Bildqualität, 8 Schritte, ~3 min. LTX Q8 + Q8-Encoder — maximale Texttreue, langsamer (Swap bei 32 GiB RAM). LTX hires — 320x192-Entwurf, x2 auf 640x384 skaliert, am schärfsten und längsten. LTX läuft im eigenen Prozess (DGL), die Daemon-Option gilt dafür nicht.",
       "video.modelApplied": "Das Modell gilt für den nächsten Clip"},
"es": {"video.videoModel": "Modelo de vídeo",
       "video.videoModelHelp": "MiniMax-H3 Q4 — 4 pasos, vídeo con sonido estéreo, el más rápido (por defecto; funciona con el demonio). LTX-2.5 Q8 con codificador Q4 — mejor calidad de imagen, 8 pasos, ~3 min. LTX Q8 + codificador Q8 — máxima comprensión del texto, más lento (swap en 32 GiB de RAM). LTX hires — borrador 320x192 ampliado ×2 a 640x384, el más nítido y largo. LTX corre en su propio proceso (DGL); la opción del demonio no aplica.",
       "video.modelApplied": "El modelo se aplica al siguiente clip"},
"fr": {"video.videoModel": "Modèle vidéo",
       "video.videoModelHelp": "MiniMax-H3 Q4 — 4 étapes, vidéo avec son stéréo, le plus rapide (par défaut ; fonctionne avec le démon). LTX-2.5 Q8 avec encodeur Q4 — meilleure qualité d'image, 8 étapes, ~3 min. LTX Q8 + encodeur Q8 — compréhension du texte maximale, plus lent (swap sur 32 Gio de RAM). LTX hires — ébauche 320x192 agrandie ×2 en 640x384, le plus net et le plus long. LTX tourne dans son propre processus (DGL) ; l'option démon ne s'y applique pas.",
       "video.modelApplied": "Le modèle s'applique au clip suivant"},
"he": {"video.videoModel": "מודל וידאו",
       "video.videoModelHelp": "MiniMax-H3 Q4 — 4 צעדים, וידאו עם סטריאו, המהיר ביותר (ברירת מחדל; עובד עם הדמון). LTX-2.5 Q8 עם מקודד Q4 — איכות תמונה גבוהה יותר, 8 צעדים, ~3 דק'. LTX Q8 + מקודד Q8 — הבנת טקסט מקסימלית, איטי יותר (החלפה ב-32 GiB RAM). LTX hires — טיוטת 320x192 מוגדלת ×2 ל-640x384, החד והארוך ביותר. LTX רץ בתהליך משלו (DGL); אפשרות הדמון אינה חלה עליו.",
       "video.modelApplied": "המודל יחול על הקליפ הבא"},
"ja": {"video.videoModel": "動画モデル",
       "video.videoModelHelp": "MiniMax-H3 Q4 — 4 ステップ、ステレオ音声付き、最速（既定、デーモン対応）。LTX-2.5 Q8（Q4 テキストエンコーダー）— 画質が高い、8 ステップ、約 3 分。LTX Q8 + Q8 エンコーダー — テキスト理解が最大、より遅い（32 GiB RAM でスワップ）。LTX hires — 320x192 の下書きを ×2 で 640x384 に、最も精細で長い。LTX は独自プロセス（DGL）で動作し、デーモン設定は適用されません。",
       "video.modelApplied": "モデルは次のクリップに適用されます"},
"ko": {"video.videoModel": "비디오 모델",
       "video.videoModelHelp": "MiniMax-H3 Q4 — 4단계, 스테레오 사운드 포함, 가장 빠름(기본, 데몬 지원). LTX-2.5 Q8(Q4 텍스트 인코더) — 화질 향상, 8단계, 약 3분. LTX Q8 + Q8 인코더 — 텍스트 이해 최대, 느림(32 GiB RAM에서 스왑). LTX hires — 320x192 초안을 ×2로 640x384, 가장 선명하고 오래 걸림. LTX는 자체 프로세스(DGL)로 실행되며 데몬 옵션은 적용되지 않습니다.",
       "video.modelApplied": "모델이 다음 클립에 적용됩니다"},
"pt": {"video.videoModel": "Modelo de vídeo",
       "video.videoModelHelp": "MiniMax-H3 Q4 — 4 passos, vídeo com som estéreo, o mais rápido (padrão; funciona com o daemon). LTX-2.5 Q8 com codificador Q4 — imagem melhor, 8 passos, ~3 min. LTX Q8 + codificador Q8 — compreensão máxima do texto, mais lento (swap em 32 GiB de RAM). LTX hires — rascunho 320x192 ampliado ×2 para 640x384, o mais nítido e longo. LTX roda em processo próprio (DGL); a opção de daemon não vale para ele.",
       "video.modelApplied": "O modelo vale para o próximo clipe"},
"zh": {"video.videoModel": "视频模型",
       "video.videoModelHelp": "MiniMax-H3 Q4 — 4 步，带立体声，最快（默认；支持守护进程）。LTX-2.5 Q8 + Q4 文本编码器 — 画质更高，8 步，约 3 分钟。LTX Q8 + Q8 编码器 — 文本理解最强，更慢（32 GiB 内存下会换页）。LTX hires — 320x192 草稿 ×2 放大到 640x384，最锐利也最久。LTX 在独立进程（DGL）中运行，守护进程选项不适用。",
       "video.modelApplied": "模型将用于下一个片段"},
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
