import re, os, json, sys

BL = ["Идея", "Алгоритм", "Реализация", "Чем закончилось"]
HERE = os.path.dirname(os.path.abspath(__file__))


def blocks(path):
    t = open(path, encoding="utf-8", newline="").read()
    cr = t.count("\r")
    t = t.replace("\r\n", "\n")
    out = {}
    for n in BL:
        m = re.search(r"\*\*" + n + r"\.\*\* ?(.*?)(?=\n\*\*|\n## |\n<!--|\Z)", t, re.S)
        out[n] = m.group(1).strip() if m else None
    return cr, out


def main():
    sk = os.path.join(HERE, "out-r25", "process", "strata", "01-7b8b96ab9b2dcd81.md")
    ac = os.path.join(HERE, "aftercards", "process", "strata", "03-7b8b96ab9b2dcd81.md")
    side = os.path.join(HERE, "meta", "distill-retell-2026-12-04.files.json")
    d = json.load(open(side, encoding="utf-8"))
    entries = d.get("entries", d if isinstance(d, list) else [])
    print("сайдекар: записей", len(entries))
    for e in entries:
        print("  ключи:", sorted(e.keys()))
        print("   idea", len(str(e.get("idea", ""))), "algo", len(str(e.get("algo", ""))),
              "numberBases", e.get("numberBases"))
    csr, a = blocks(sk)
    car, b = blocks(ac)
    print("CR: скелет", csr, "пилот", car)
    print("размер: скелет", os.path.getsize(sk), "пилот", os.path.getsize(ac))
    for n in BL:
        x, y = a[n], b[n]
        if x is None or y is None:
            print(n, "БЛОК НЕ НАЙДЕН", "скелет", "нет" if x is None else len(x),
                  "пилот", "нет" if y is None else len(y))
            continue
        print(n, "скелет", len(x), "пилот", len(y), "РАВНЫ" if x == y else "различаются")
    matched = sum(1 for n in BL if a[n] and a[n] == b[n])
    print("ИТОГ: блоков, побайтово равных скелету в пилоте:", matched, "из", len(BL))


if __name__ == "__main__":
    main()
