#!/usr/bin/env python
"""VIDEO-MINIMAX: append the Video tab's keys to every web locale without touching the existing bytes
(no re-sorting, no re-indent: the file's current order and formatting stay as they are)."""
import json
import pathlib
import sys

LOC = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/serve/web/locales")

T = {
"en": {
 "tab.video": "Video", "video.title": "Make a video", "video.prompt": "Describe the video\u2026",
 "video.generate": "Generate",
 "video.help.title": "Which settings: faster or better",
 "video.help.size": "Size: 640x384 is the model's own size, 512x288 is faster; larger sizes take longer.",
 "video.help.frames": "Frames: at 24 fps, 25 frames are about one second; more frames take longer.",
 "video.help.fps": "FPS: MiniMax-H3 is trained at 24 fps; lower values give a slower-looking clip.",
 "video.help.model": "Video runs on MiniMax-H3: 4 steps, picture and stereo sound in one file. The first run is slow (the model loads from disk).",
 "video.help.sound": "The clip carries its own soundtrack; the text encoder runs on the CPU so the model fits the card.",
 "video.hint": "One job at a time; a chat request waits for it (and the other way round).",
 "video.busy": "Generating\u2026 (the first run can take 10 minutes or more)",
 "video.done": "Done. Right-click the video to save it.", "video.failed": "No video"},
"ru": {
 "tab.video": "Видео", "video.title": "Сделать видео", "video.prompt": "Опишите видео\u2026",
 "video.generate": "Сгенерировать",
 "video.help.title": "Какие настройки быстрее или качественнее",
 "video.help.size": "Размер: 640x384 — собственный размер модели, 512x288 быстрее; больше — дольше.",
 "video.help.frames": "Кадры: при 24 к/с 25 кадров — примерно секунда; больше кадров — дольше.",
 "video.help.fps": "FPS: MiniMax-H3 обучен на 24 к/с; меньшее значение даёт замедленный вид.",
 "video.help.model": "Видео делает MiniMax-H3: 4 шага, картинка и стереозвук в одном файле. Первый запуск долгий (модель читается с диска).",
 "video.help.sound": "Клип несёт собственную звуковую дорожку; текстовый энкодер работает на CPU, чтобы модель поместилась в карту.",
 "video.hint": "Одна задача за раз; запрос чата ждёт её (и наоборот).",
 "video.busy": "Генерирую\u2026 (первый запуск может занять 10 минут и больше)",
 "video.done": "Готово. Правый клик по видео — сохранить.", "video.failed": "Не вышло видео"},
"de": {
 "tab.video": "Video", "video.title": "Ein Video erstellen", "video.prompt": "Beschreibe das Video\u2026",
 "video.generate": "Erzeugen",
 "video.help.title": "Welche Einstellungen: schneller oder besser",
 "video.help.size": "Größe: 640x384 ist die eigene Größe des Modells, 512x288 ist schneller; größer dauert länger.",
 "video.help.frames": "Bilder: bei 24 fps sind 25 Bilder etwa eine Sekunde; mehr Bilder dauern länger.",
 "video.help.fps": "FPS: MiniMax-H3 ist auf 24 fps trainiert; kleinere Werte wirken langsamer.",
 "video.help.model": "Video läuft auf MiniMax-H3: 4 Schritte, Bild und Stereoton in einer Datei. Der erste Lauf ist langsam (das Modell wird von der Platte geladen).",
 "video.help.sound": "Der Clip bringt seine Tonspur mit; der Text-Encoder läuft auf der CPU, damit das Modell auf die Karte passt.",
 "video.hint": "Eine Aufgabe zur Zeit; eine Chat-Anfrage wartet darauf (und umgekehrt).",
 "video.busy": "Erzeuge\u2026 (der erste Lauf kann 10 Minuten oder mehr dauern)",
 "video.done": "Fertig. Rechtsklick auf das Video zum Speichern.", "video.failed": "Kein Video"},
"es": {
 "tab.video": "Vídeo", "video.title": "Crear un vídeo", "video.prompt": "Describe el vídeo\u2026",
 "video.generate": "Generar",
 "video.help.title": "Qué ajustes: más rápido o mejor",
 "video.help.size": "Tamaño: 640x384 es el tamaño propio del modelo, 512x288 es más rápido; más grande tarda más.",
 "video.help.frames": "Fotogramas: a 24 fps, 25 fotogramas son como un segundo; más fotogramas tardan más.",
 "video.help.fps": "FPS: MiniMax-H3 está entrenado a 24 fps; valores menores dan un aspecto más lento.",
 "video.help.model": "El vídeo lo hace MiniMax-H3: 4 pasos, imagen y sonido estéreo en un solo archivo. La primera ejecución es lenta (el modelo se carga del disco).",
 "video.help.sound": "El clip lleva su propia banda sonora; el codificador de texto va en la CPU para que el modelo quepa en la tarjeta.",
 "video.hint": "Una tarea a la vez; una petición de chat espera por ella (y al revés).",
 "video.busy": "Generando\u2026 (la primera vez puede tardar 10 minutos o más)",
 "video.done": "Listo. Clic derecho en el vídeo para guardarlo.", "video.failed": "Sin vídeo"},
"fr": {
 "tab.video": "Vidéo", "video.title": "Créer une vidéo", "video.prompt": "Décrivez la vidéo\u2026",
 "video.generate": "Générer",
 "video.help.title": "Quels réglages : plus rapide ou meilleur",
 "video.help.size": "Taille : 640x384 est la taille propre du modèle, 512x288 est plus rapide ; plus grand prend plus de temps.",
 "video.help.frames": "Images : à 24 i/s, 25 images font environ une seconde ; plus d'images prennent plus de temps.",
 "video.help.fps": "IPS : MiniMax-H3 est entraîné à 24 i/s ; des valeurs plus basses donnent un rendu plus lent.",
 "video.help.model": "La vidéo tourne sur MiniMax-H3 : 4 étapes, image et son stéréo dans un seul fichier. Le premier lancement est lent (le modèle est lu du disque).",
 "video.help.sound": "Le clip porte sa propre bande-son ; l'encodeur de texte tourne sur le CPU pour que le modèle tienne sur la carte.",
 "video.hint": "Une tâche à la fois ; une requête de chat l'attend (et inversement).",
 "video.busy": "Génération\u2026 (le premier lancement peut prendre 10 minutes ou plus)",
 "video.done": "Terminé. Clic droit sur la vidéo pour l'enregistrer.", "video.failed": "Pas de vidéo"},
"he": {
 "tab.video": "וידאו", "video.title": "יצירת וידאו", "video.prompt": "תארו את הווידאו\u2026",
 "video.generate": "צור",
 "video.help.title": "אילו הגדרות: מהיר יותר או טוב יותר",
 "video.help.size": "גודל: 640x384 הוא הגודל המקורי של המודל, 512x288 מהיר יותר; גדול יותר לוקח יותר זמן.",
 "video.help.frames": "פריימים: ב-24 fps, 25 פריימים הם כשנייה; יותר פריימים לוקחים יותר זמן.",
 "video.help.fps": "FPS: MiniMax-H3 אומן על 24 fps; ערכים נמוכים יותר נותנים מראה איטי.",
 "video.help.model": "הווידאו נוצר על ידי MiniMax-H3: 4 צעדים, תמונה וצליל סטריאו בקובץ אחד. ההרצה הראשונה איטית (המודל נטען מהדיסק).",
 "video.help.sound": "הקליפ נושא את פס הקול שלו; מקודד הטקסט רץ על ה-CPU כדי שהמודל ייכנס לכרטיס.",
 "video.hint": "משימה אחת בכל פעם; בקשת צ'אט ממתינה לה (ולהיפך).",
 "video.busy": "יוצר\u2026 (ההרצה הראשונה עשויה לקחת 10 דקות או יותר)",
 "video.done": "מוכן. קליק ימני על הווידאו לשמירה.", "video.failed": "אין וידאו"},
"ja": {
 "tab.video": "動画", "video.title": "動画を作る", "video.prompt": "動画を描写\u2026",
 "video.generate": "生成",
 "video.help.title": "設定の違い：速いか高品質か",
 "video.help.size": "サイズ: 640x384 はモデル本来のサイズ、512x288 はより速い。大きくすると時間がかかる。",
 "video.help.frames": "フレーム: 24 fps で 25 フレームは約1秒。多いほど時間がかかる。",
 "video.help.fps": "FPS: MiniMax-H3 は 24 fps で学習。低い値はスローに見える。",
 "video.help.model": "動画は MiniMax-H3: 4ステップ、映像とステレオ音声が1ファイルに。初回は遅い（モデルをディスクから読む）。",
 "video.help.sound": "クリップは独自の音声トラックを持ち、テキストエンコーダはカードに収めるため CPU で動く。",
 "video.hint": "同時に1ジョブ。チャット要求はそれを待つ（逆も同様）。",
 "video.busy": "生成中\u2026（初回は10分以上かかることがあります）",
 "video.done": "完了。右クリックで保存。", "video.failed": "動画なし"},
"ko": {
 "tab.video": "비디오", "video.title": "비디오 만들기", "video.prompt": "비디오를 설명하세요\u2026",
 "video.generate": "생성",
 "video.help.title": "설정 차이: 빠르게 또는 더 좋게",
 "video.help.size": "크기: 640x384는 모델의 기본 크기, 512x288이 더 빠릅니다; 클수록 오래 걸립니다.",
 "video.help.frames": "프레임: 24 fps에서 25프레임은 약 1초; 많을수록 오래 걸립니다.",
 "video.help.fps": "FPS: MiniMax-H3는 24 fps로 학습되었습니다; 낮은 값은 느리게 보입니다.",
 "video.help.model": "비디오는 MiniMax-H3: 4단계, 영상과 스테레오 사운드가 한 파일에. 첫 실행은 느립니다(모델을 디스크에서 읽음).",
 "video.help.sound": "클립은 자체 사운드트랙을 가지며, 텍스트 인코더는 모델이 카드에 들어가도록 CPU에서 실행됩니다.",
 "video.hint": "한 번에 하나의 작업; 채팅 요청은 그것을 기다립니다(반대도 마찬가지).",
 "video.busy": "생성 중\u2026 (첫 실행은 10분 이상 걸릴 수 있음)",
 "video.done": "완료. 비디오를 마우스 오른쪽 클릭해 저장.", "video.failed": "비디오 없음"},
"pt": {
 "tab.video": "Vídeo", "video.title": "Criar um vídeo", "video.prompt": "Descreva o vídeo\u2026",
 "video.generate": "Gerar",
 "video.help.title": "Quais ajustes: mais rápido ou melhor",
 "video.help.size": "Tamanho: 640x384 é o tamanho próprio do modelo, 512x288 é mais rápido; maior demora mais.",
 "video.help.frames": "Quadros: a 24 fps, 25 quadros são cerca de um segundo; mais quadros demoram mais.",
 "video.help.fps": "FPS: o MiniMax-H3 é treinado a 24 fps; valores menores dão um aspecto mais lento.",
 "video.help.model": "O vídeo roda no MiniMax-H3: 4 passos, imagem e som estéreo num só arquivo. A primeira execução é lenta (o modelo é lido do disco).",
 "video.help.sound": "O clipe traz sua própria trilha; o codificador de texto roda na CPU para o modelo caber na placa.",
 "video.hint": "Uma tarefa por vez; um pedido de chat espera por ela (e vice-versa).",
 "video.busy": "Gerando\u2026 (a primeira execução pode levar 10 minutos ou mais)",
 "video.done": "Pronto. Clique direito no vídeo para salvar.", "video.failed": "Sem vídeo"},
"zh": {
 "tab.video": "视频", "video.title": "生成视频", "video.prompt": "描述视频\u2026",
 "video.generate": "生成",
 "video.help.title": "设置取舍：更快还是更好",
 "video.help.size": "尺寸：640x384 是模型原生尺寸，512x288 更快；越大越慢。",
 "video.help.frames": "帧数：24 fps 下 25 帧约一秒；帧数越多越慢。",
 "video.help.fps": "FPS：MiniMax-H3 按 24 fps 训练；更低的值看起来更慢。",
 "video.help.model": "视频由 MiniMax-H3 生成：4 步，画面与立体声在同一文件。首次运行较慢（从磁盘加载模型）。",
 "video.help.sound": "片段自带音轨；文本编码器在 CPU 上运行，以便模型放进显卡。",
 "video.hint": "一次一个任务；聊天请求会等待它（反之亦然）。",
 "video.busy": "生成中\u2026（首次可能要 10 分钟以上）",
 "video.done": "完成。右键保存视频。", "video.failed": "未生成视频"},
}


def main() -> int:
    for lang, table in T.items():
        p = LOC / f"{lang}.json"
        text = p.read_text(encoding="utf-8")
        if '"tab.video"' in text:
            print(f"{lang}: already")
            continue
        obj = json.loads(text)                      # the file is valid JSON before we touch it
        missing = [k for k in table if k not in obj]
        head = text.rstrip()
        assert head.endswith("}"), p
        body = head[:-1].rstrip()                    # drop the closing brace, keep every byte before it
        lines = ",\n".join(f'  {json.dumps(k, ensure_ascii=False)}: {json.dumps(table[k], ensure_ascii=False)}'
                           for k in table)
        p.write_text(body + ",\n" + lines + "\n}\n", encoding="utf-8")
        json.loads(p.read_text(encoding="utf-8"))
        print(f"{lang}: +{len(missing)} (appended, existing bytes kept)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
