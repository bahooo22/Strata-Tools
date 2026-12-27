"""Замер скорости qwen4 через запущенный START-HERE: prefill и генерация на промпте нужной длины.

    python qwen4_speed_probe.py --url http://127.0.0.1:8080 --tokens 32000 --max-new 128

Промпт собирается повторением абзаца до примерно `--tokens` токенов (по ~3.5 символа на токен);
печатает время до первого байта, usage и timings сервера (prompt/predicted в секунду), если он их отдаёт.
"""
import argparse
import json
import time
import urllib.request

FILLER = ("Станция ранним утром: пар над путями, стрелки в инее, семафоры, длинный состав у платформы. "
          "Дежурный обходит вагоны, машинист проверяет давление, пассажиры ждут первый поезд. ")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--tokens", type=int, default=32000, help="желаемая длина промпта в токенах (примерно)")
    ap.add_argument("--max-new", type=int, default=128)
    a = ap.parse_args()
    body_text = ("Перескажи одним абзацем и продолжи список фактов.\n" + FILLER * max(1, a.tokens * 7 // 1300))
    body = json.dumps({"model": "abiray", "max_tokens": a.max_new, "stream": False,
                       "messages": [{"role": "user", "content": body_text}]}).encode()
    req = urllib.request.Request(a.url.rstrip("/") + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=3600) as r:
        first = r.read(1)
        j = json.loads(first + r.read())
    dt = time.time() - t0
    usage = j.get("usage") or {}
    prompt_n = usage.get("prompt_tokens")
    out_n = usage.get("completion_tokens")
    print(f"промпт: {len(body_text)} символов -> {prompt_n} токенов; ответ: {out_n} токенов за {dt:.1f} с")
    timings = j.get("timings") or {}
    if timings:
        pp = timings.get("prompt_per_second") or timings.get("prompt_per_sec")
        tg = timings.get("predicted_per_second") or timings.get("predicted_per_sec")
        print(f"timings: prefill {timings.get('prompt_n')} ток · {timings.get('prompt_ms', 0) / 1000:.1f} с"
              + (f" = {pp:.0f} ток/с" if pp else "") +
              f"; генерация {timings.get('predicted_n')} ток · {timings.get('predicted_ms', 0) / 1000:.1f} с"
              + (f" = {tg:.1f} ток/с" if tg else ""))
    if prompt_n and out_n:
        print(f"сквозная: {out_n / dt:.1f} ток/с (с учётом чтения промпта)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
