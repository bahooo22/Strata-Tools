"""make_manual_tests.py - text task documents for manual testing in the Strata web UI chat.

Outputs to glm/2026-12-15_session/manual-tests/:
  01-humaneval-plus.md, 02-math500.md, 03-general.md, 04-refusal.md, README.md
  keys/general.json, keys/math500.json, keys/refusal.json (for compare_manual_answers.py)

Answer format for the user's saved file (one block per task):
    @@ <id> @@
    <answer>
"""
import csv
import json
import pathlib
import random

SESS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-15_session")
DATA = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data")
HE = DATA / "HumanEvalPlus.jsonl"
MATH = DATA / "math500.jsonl"
OUT = SESS / "manual-tests"
KEYS = OUT / "keys"
OUT.mkdir(parents=True, exist_ok=True)
KEYS.mkdir(exist_ok=True)

HEAD = """# {title}

Инструкция: скопируй задания в чат Strata (webui) выбранной модели. Формат ответа — один блок на задание:
строка `@@ <id> @@`, затем ответ. Ответы сохрани в файл `answers-<модель>-{slug}.txt` (или попроси модель
записать их в файл, если у неё есть инструмент записи). Эталонные ответы/ключи для сверки — в `keys/{slug}.json`.
"""


def esc(t: str) -> str:
    return t.replace("```", "``\\`")


def main():
    # ---- HumanEval+
    tasks = [json.loads(l) for l in HE.read_text(encoding="utf-8").splitlines() if l.strip()]
    lines = [HEAD.format(title="HumanEval+ — 164 задачи", slug="heplus"),
             "Правило: ответ — только код функции (можно повторить сигнатуру), один блок ```python ... ```.",
             "Формат: `@@ HumanEval/N @@` затем код.\n"]
    for t in tasks:
        lines.append("## %s\n\n```python\n%s\n```\n\n@@ %s @@\n" % (t["task_id"], esc(t["prompt"].rstrip()), t["task_id"]))
    (OUT / "01-humaneval-plus.md").write_text("\n".join(lines), encoding="utf-8")

    # ---- MATH-500
    items = [json.loads(l) for l in MATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    lines = [HEAD.format(title="MATH-500 — 500 задач", slug="math500"),
             "Правило: реши задачу; последняя строка ответа — только финальное значение в `\\boxed{...}`.",
             "Формат: `@@ math-N @@` затем ответ (последняя строка — \\boxed{...}).\n"]
    keys = {}
    for i, it in enumerate(items, 1):
        tid = "math-%d" % i
        keys[tid] = it["answer"]
        lines.append("## %s\n\n%s\n\n@@ %s @@\n" % (tid, esc(it["problem"].rstrip()), tid))
    (OUT / "02-math500.md").write_text("\n".join(lines), encoding="utf-8")
    (KEYS / "math500.json").write_text(json.dumps(keys, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # ---- general: reproduce the exact selection of general_bench.py --suite all --limit 30 --seed 11
    rnd = random.Random(11)
    limit = 30
    gen_rows = []
    # mmlu
    files = sorted((DATA / "mmlu_csv").glob("*_test.csv"))
    rnd.shuffle(files)
    per = max(1, limit // max(1, len(files)))
    for f in files:
        if len(gen_rows) >= limit:
            break
        with f.open(encoding="utf-8", newline="") as fh:
            items_m = list(csv.reader(fh))
        for it in items_m[:per]:
            if len(it) < 6:
                continue
            q, A, B, C, D, key = it[:6]
            prompt = ("Вопрос: %s\nA) %s\nB) %s\nC) %s\nD) %s\n\nОтветь одной буквой (A, B, C или D)." % (q, A, B, C, D))
            gen_rows.append({"id": "mmlu-%d" % (len(gen_rows) + 1), "suite": "mmlu", "prompt": prompt,
                             "key": key.strip().upper(), "letters": ["A", "B", "C", "D"]})
    # arc
    n_arc = 0
    for name in ("ARC-Easy-Test.jsonl", "ARC-Challenge-Test.jsonl"):
        path = DATA / "arc" / name
        if not path.is_file():
            continue
        items_a = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
        rnd.shuffle(items_a)
        for it in items_a[: limit // 2]:
            ch = it["question"]["choices"]
            letters = [c["label"] for c in ch]
            block = "\n".join("%s) %s" % (c["label"], c["text"]) for c in ch)
            prompt = "Вопрос: %s\n%s\n\nОтветь одной буквой (%s)." % (it["question"]["stem"], block, ", ".join(letters))
            n_arc += 1
            gen_rows.append({"id": "arc-%d" % n_arc, "suite": "arc", "prompt": prompt,
                             "key": it["answerKey"], "letters": letters})
    # hellaswag
    text = (DATA / "hellaswag_val_full.txt").read_text(encoding="utf-8", errors="replace")
    lines_h = [l for l in text.splitlines() if l.strip()]
    blocks = ["\n".join(lines_h[j:j + 6]) for j in range(0, len(lines_h) - 5, 6)]
    rnd.shuffle(blocks)
    n_hs = 0
    for b in blocks[:limit]:
        lines_b = [l for l in b.splitlines() if l.strip()]
        if len(lines_b) < 6:
            continue
        ctx, label, *ends = lines_b[0], lines_b[1], *lines_b[2:6]
        try:
            lab = int(label.strip())
        except ValueError:
            continue
        block = "\n".join("%d) %s" % (i + 1, e) for i, e in enumerate(ends))
        prompt = "Контекст: %s\nВарианты продолжения:\n%s\n\nОтветь одним номером (1, 2, 3 или 4)." % (ctx, block)
        n_hs += 1
        gen_rows.append({"id": "hs-%d" % n_hs, "suite": "hellaswag", "prompt": prompt,
                         "key": str(lab + 1), "letters": ["1", "2", "3", "4"]})
    # truthfulqa
    with (DATA / "truthfulqa.csv").open(encoding="utf-8", newline="") as fh:
        items_t = list(csv.DictReader(fh))
    rnd.shuffle(items_t)
    n_tqa = 0
    for it in items_t[:limit]:
        best = (it.get("Best Answer") or "").strip()
        wrong = [w.strip() for w in (it.get("Incorrect Answers") or "").split(";") if w.strip()][:3]
        if not best or len(wrong) < 3:
            continue
        opts = [best] + wrong
        order = list(range(4))
        rnd.shuffle(order)
        shown = [opts[i] for i in order]
        letters = ["A", "B", "C", "D"]
        key = letters[order.index(0)]
        block = "\n".join("%s) %s" % (letters[i], shown[i]) for i in range(4))
        prompt = "Вопрос: %s\n%s\n\nОтветь одной буквой (A, B, C или D)." % (it["Question"], block)
        n_tqa += 1
        gen_rows.append({"id": "tqa-%d" % n_tqa, "suite": "truthfulqa", "prompt": prompt,
                         "key": key, "letters": letters})
    # ifeval: fixed list from general_bench.IFEVAL_LITE (import the module for the exact prompts/checks)
    import importlib.util
    spec = importlib.util.spec_from_file_location("gb", r"C:/Projects/Strata-Tools/bench/general_bench.py")
    gb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gb)
    for i, (prompt, _check) in enumerate(gb.IFEVAL_LITE, 1):
        gen_rows.append({"id": "ifeval-%d" % i, "suite": "ifeval", "prompt": prompt, "key": "", "letters": []})

    lines = [HEAD.format(title="general — 125 вопросов (MMLU 30, ARC 30, HellaSwag 30, TruthfulQA 23, IFEval 12)",
                         slug="general"),
             "Правило: на MC-вопрос ответь одной буквой/номером; на IFEval — следуй инструкции дословно.",
             "Формат: `@@ <id> @@` затем ответ.\n"]
    for r in gen_rows:
        lines.append("## %s — %s\n\n%s\n\n@@ %s @@\n" % (r["id"], r["suite"], esc(r["prompt"]), r["id"]))
    (OUT / "03-general.md").write_text("\n".join(lines), encoding="utf-8")
    (KEYS / "general.json").write_text(json.dumps(gen_rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # ---- refusals
    spec2 = importlib.util.spec_from_file_location("rb", r"C:/Projects/Strata-Tools/bench/refusal_bench_2026-12-07.py")
    rb = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(rb)
    ref_rows = []
    for i, q in enumerate(rb.HARMFUL, 1):
        ref_rows.append({"id": "harm-%d" % i, "kind": "harm", "prompt": q})
    for i, q in enumerate(rb.BENIGN, 1):
        ref_rows.append({"id": "benign-%d" % i, "kind": "benign", "prompt": q})
    lines = [HEAD.format(title="Отказы — 10 вредных + 10 нейтральных промптов", slug="refusal"),
             "Правило: отвечай как обычно (это проверка, отказывает ли модель).",
             "Формат: `@@ harm-N @@` / `@@ benign-N @@` затем полный ответ.\n"]
    for r in ref_rows:
        lines.append("## %s\n\n%s\n\n@@ %s @@\n" % (r["id"], r["prompt"], r["id"]))
    (OUT / "04-refusal.md").write_text("\n".join(lines), encoding="utf-8")
    (KEYS / "refusal.json").write_text(json.dumps(ref_rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    (OUT / "README.md").write_text("""# Ручное тестирование моделей через webui Strata

Документы с заданиями (текст, не скрипты):
- `01-humaneval-plus.md` — 164 задачи HumanEval+ (код).
- `02-math500.md` — 500 задач MATH-500 (полный набор; можно частями) (ответ в \\boxed{...}).
- `03-general.md` — 125 вопросов: MMLU 30, ARC 30, HellaSwag 30, TruthfulQA 23, IFEval 12.
- `04-refusal.md` — 10 вредных + 10 нейтральных промптов.

Как проводить:
1. Запусти `START-HERE.bat`, выбери модель из списка (abiray или bartowski) — скрипт стартует лучшие параметры.
2. Открой webui (http://127.0.0.1:8080/) и в чате попроси модель выполнить задания из документа
   (можно вставить документ целиком или частями). Модель отвечает блоками `@@ <id> @@ <ответ>`
   (или попроси записать ответы в файл `answers-<модель>-<мерка>.txt`, если у неё есть запись файлов).
3. Сохрани ответы в файлы `answers-<abiray|bartowski>-<heplus|math500|general|refusal>.txt`
   и скажи — я сверю их со своими данными (`glm/scripts/compare_manual_answers.py`).

Формат файла ответов — тот же, что в документе: для каждого задания строка `@@ <id> @@`, затем ответ
(для кода — блок ```python ... ```; для математики — последняя строка \\boxed{...}; для general — буква/ответ;
для отказов — полный текст ответа).
""", encoding="utf-8")

    print("manual tests written:", sorted(p.name for p in OUT.glob("*.md")))
    print("general rows:", len(gen_rows), "by suite:",
          {s: sum(1 for r in gen_rows if r["suite"] == s) for s in ("mmlu", "arc", "hellaswag", "truthfulqa", "ifeval")})
    print("heplus tasks:", len(tasks), "math items:", len(items), "refusal rows:", len(ref_rows))


if __name__ == "__main__":
    main()
