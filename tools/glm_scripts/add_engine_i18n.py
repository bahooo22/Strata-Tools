import json
import pathlib

LOC = pathlib.Path("C:/Projects/Strata-3060Ti/engine/terminal/serve/web/locales")
EN_HELP = ("Own process starts a fresh sd-cli per request: reliable, but every request pays the 2-10 min weight load. "
           "The sd-server daemon keeps the model in memory: repeat clips about 25 s instead of about 137 s (measured "
           "-82 %); on 32 GiB RAM it owns the memory, so chat needs the daemon stopped.")
EN_DHELP = ("Start/stop the background sd-server. A running daemon holds about 27 GiB of RAM; the status shows whether "
            "it answers. Changing the engine applies at once (the server reads it per request).")
T = {
"en": {"video.engine": "Video engine", "video.engineCli": "Own process (sd-cli)",
       "video.engineServer": "sd-server daemon (model stays loaded)", "video.engine.help": EN_HELP,
       "video.serverUrl": "sd-server address", "video.daemon": "sd-server daemon",
       "video.daemonStart": "Start daemon", "video.daemonStop": "Stop daemon", "video.daemonHelp": EN_DHELP,
       "video.daemonOn": "running", "video.daemonOff": "stopped",
       "video.engineApplied": "The engine applies to the next clip"},
"ru": {"video.engine": "Движок видео", "video.engineCli": "Свой процесс (sd-cli)",
       "video.engineServer": "Демон sd-server (модель остаётся в памяти)",
       "video.engine.help": "Свой процесс запускает новый sd-cli на каждый запрос: надёжно, но каждая загрузка весов — 2–10 мин. Демон sd-server держит модель в памяти: повторные клипы ~25 с вместо ~137 с (замер −82 %); на 32 ГиБ RAM он занимает всю память — чату нужен остановленный демон.",
       "video.serverUrl": "Адрес sd-server", "video.daemon": "Демон sd-server",
       "video.daemonStart": "Запустить демон", "video.daemonStop": "Остановить демон",
       "video.daemonHelp": "Запуск/остановка фонового sd-server. Работающий демон занимает ~27 ГиБ RAM; статус показывает, отвечает ли он. Смена движка применяется сразу (сервер читает её на каждом запросе).",
       "video.daemonOn": "работает", "video.daemonOff": "остановлен",
       "video.engineApplied": "Движок применится к следующему клипу"},
"de": {"video.engine": "Video-Engine", "video.engineCli": "Eigener Prozess (sd-cli)",
       "video.engineServer": "sd-server-Daemon (Modell bleibt im Speicher)",
       "video.engine.help": "Der eigene Prozess startet pro Anfrage ein neues sd-cli: zuverlässig, aber jede Anfrage zahlt 2–10 min Ladezeit. Der sd-server-Daemon hält das Modell im Speicher: Wiederholungen ~25 s statt ~137 s (−82 % gemessen); auf 32 GiB RAM belegt er den Speicher, der Chat braucht den gestoppten Daemon.",
       "video.serverUrl": "sd-server-Adresse", "video.daemon": "sd-server-Daemon",
       "video.daemonStart": "Daemon starten", "video.daemonStop": "Daemon stoppen",
       "video.daemonHelp": "Startet/stoppt den sd-server im Hintergrund. Ein laufender Daemon belegt ~27 GiB RAM; der Status zeigt, ob er antwortet. Die Engine-Umstellung gilt sofort (pro Anfrage gelesen).",
       "video.daemonOn": "läuft", "video.daemonOff": "gestoppt",
       "video.engineApplied": "Die Engine gilt für den nächsten Clip"},
"es": {"video.engine": "Motor de vídeo", "video.engineCli": "Proceso propio (sd-cli)",
       "video.engineServer": "Demonio sd-server (el modelo queda en memoria)",
       "video.engine.help": "El proceso propio inicia un sd-cli nuevo por petición: fiable, pero cada petición paga 2–10 min de carga. El demonio sd-server mantiene el modelo en memoria: repeticiones ~25 s en vez de ~137 s (−82 % medido); en 32 GiB de RAM ocupa la memoria, el chat necesita el demonio detenido.",
       "video.serverUrl": "Dirección de sd-server", "video.daemon": "Demonio sd-server",
       "video.daemonStart": "Iniciar demonio", "video.daemonStop": "Detener demonio",
       "video.daemonHelp": "Inicia/detiene el sd-server en segundo plano. Un demonio activo ocupa ~27 GiB de RAM; el estado indica si responde. El cambio de motor se aplica al momento (se lee por petición).",
       "video.daemonOn": "activo", "video.daemonOff": "detenido",
       "video.engineApplied": "El motor se aplica al siguiente clip"},
"fr": {"video.engine": "Moteur vidéo", "video.engineCli": "Processus propre (sd-cli)",
       "video.engineServer": "Démon sd-server (le modèle reste en mémoire)",
       "video.engine.help": "Le processus propre lance un sd-cli par requête : fiable, mais chaque requête paie 2–10 min de chargement. Le démon sd-server garde le modèle en mémoire : répétitions ~25 s au lieu de ~137 s (−82 % mesuré) ; sur 32 Gio de RAM il occupe la mémoire, le chat exige le démon arrêté.",
       "video.serverUrl": "Adresse sd-server", "video.daemon": "Démon sd-server",
       "video.daemonStart": "Démarrer le démon", "video.daemonStop": "Arrêter le démon",
       "video.daemonHelp": "Démarre/arrête le sd-server en arrière-plan. Un démon actif occupe ~27 Gio de RAM ; l'état indique s'il répond. Le changement de moteur s'applique aussitôt (lu à chaque requête).",
       "video.daemonOn": "actif", "video.daemonOff": "arrêté",
       "video.engineApplied": "Le moteur s'applique au clip suivant"},
"he": {"video.engine": "מנוע וידאו", "video.engineCli": "תהליך עצמאי (sd-cli)",
       "video.engineServer": "דמון sd-server (המודל נשאר בזיכרון)",
       "video.engine.help": "התהליך העצמאי מפעיל sd-cli חדש לכל בקשה: אמין, אך כל בקשה משלמת 2–10 דקות טעינה. דמון sd-server מחזיק את המודל בזיכרון: חזרות ~25 שנ' במקום ~137 שנ' (−82 % נמדד); ב-32 GiB RAM הוא תופס את הזיכרון, הצ'אט דורש דמון עצור.",
       "video.serverUrl": "כתובת sd-server", "video.daemon": "דמון sd-server",
       "video.daemonStart": "הפעל דמון", "video.daemonStop": "עצור דמון",
       "video.daemonHelp": "מפעיל/עוצר את sd-server ברקע. דמון פעיל תופס ~27 GiB RAM; הסטטוס מראה אם הוא עונה. החלפת המנוע חלה מיד (נקרא לכל בקשה).",
       "video.daemonOn": "פעיל", "video.daemonOff": "עצור",
       "video.engineApplied": "המנוע יחול על הקליפ הבא"},
"ja": {"video.engine": "動画エンジン", "video.engineCli": "独自プロセス（sd-cli）",
       "video.engineServer": "sd-server デーモン（モデル常駐）",
       "video.engine.help": "独自プロセスはリクエストごとに sd-cli を起動します：確実ですが、毎回 2〜10 分の読み込みがかかります。sd-server デーモンはモデルをメモリに保持：2 回目以降は約 137 秒→約 25 秒（−82 % 実測）。32 GiB RAM ではメモリを占めるため、チャットにはデーモン停止が必要です。",
       "video.serverUrl": "sd-server のアドレス", "video.daemon": "sd-server デーモン",
       "video.daemonStart": "デーモン起動", "video.daemonStop": "デーモン停止",
       "video.daemonHelp": "バックグラウンドの sd-server を起動/停止します。稼働中のデーモンは約 27 GiB RAM を使います。状態は応答の有無を示します。エンジン変更は次回リクエストから反映されます。",
       "video.daemonOn": "稼働中", "video.daemonOff": "停止",
       "video.engineApplied": "エンジンは次のクリップに適用されます"},
"ko": {"video.engine": "비디오 엔진", "video.engineCli": "개별 프로세스(sd-cli)",
       "video.engineServer": "sd-server 데몬(모델 상주)",
       "video.engine.help": "개별 프로세스는 요청마다 sd-cli를 새로 시작합니다: 안정적이지만 매번 2–10분 로딩이 듭니다. sd-server 데몬은 모델을 메모리에 유지합니다: 반복은 약 137초 → 약 25초(−82% 측정). 32 GiB RAM에서는 메모리를 차지하므로 채팅에는 데몬 중지가 필요합니다.",
       "video.serverUrl": "sd-server 주소", "video.daemon": "sd-server 데몬",
       "video.daemonStart": "데몬 시작", "video.daemonStop": "데몬 중지",
       "video.daemonHelp": "백그라운드 sd-server를 시작/중지합니다. 실행 중 데몬은 약 27 GiB RAM을 사용하며 상태는 응답 여부를 보여줍니다. 엔진 변경은 다음 요청부터 적용됩니다.",
       "video.daemonOn": "실행 중", "video.daemonOff": "중지됨",
       "video.engineApplied": "엔진이 다음 클립에 적용됩니다"},
"pt": {"video.engine": "Motor de vídeo", "video.engineCli": "Processo próprio (sd-cli)",
       "video.engineServer": "Daemon sd-server (o modelo fica na memória)",
       "video.engine.help": "O processo próprio inicia um sd-cli novo por pedido: confiável, mas cada pedido paga 2–10 min de carga. O daemon sd-server mantém o modelo na memória: repetições ~25 s em vez de ~137 s (−82 % medido); em 32 GiB de RAM ocupa a memória, o chat precisa do daemon parado.",
       "video.serverUrl": "Endereço do sd-server", "video.daemon": "Daemon sd-server",
       "video.daemonStart": "Iniciar daemon", "video.daemonStop": "Parar daemon",
       "video.daemonHelp": "Inicia/para o sd-server em segundo plano. Um daemon ativo ocupa ~27 GiB de RAM; o estado mostra se responde. A troca de motor vale na hora (lida por pedido).",
       "video.daemonOn": "ativo", "video.daemonOff": "parado",
       "video.engineApplied": "O motor vale para o próximo clipe"},
"zh": {"video.engine": "视频引擎", "video.engineCli": "独立进程（sd-cli）",
       "video.engineServer": "sd-server 守护进程（模型常驻）",
       "video.engine.help": "独立进程为每个请求启动新的 sd-cli：可靠，但每次都要 2–10 分钟加载。sd-server 守护进程把模型留在内存：重复约 137 秒→约 25 秒（实测 −82%）。32 GiB 内存下它占满内存，聊天需先停止守护进程。",
       "video.serverUrl": "sd-server 地址", "video.daemon": "sd-server 守护进程",
       "video.daemonStart": "启动守护进程", "video.daemonStop": "停止守护进程",
       "video.daemonHelp": "启动/停止后台 sd-server。运行中的守护进程约占 27 GiB 内存；状态显示是否响应。切换引擎立即生效（每次请求读取）。",
       "video.daemonOn": "运行中", "video.daemonOff": "已停止",
       "video.engineApplied": "引擎将用于下一个片段"},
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
