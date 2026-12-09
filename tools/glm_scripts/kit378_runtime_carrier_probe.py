# Разведка носителя автономного интерпретатора для комплекта (задача 362).
# Ничего не устанавливает: читает пин из packaging/package_terminal.py, находит кэш,
# раскладывает тариф по файлам и говорит, что именно уедет в kit\runtime\.
# Вердикт: 0 = носитель измерен, 2 = измерить не удалось (нет кэша и нет сети).
import sys, hashlib, tarfile, tempfile, pathlib, urllib.request, json

sys.path.insert(0, str(pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\packaging")))
import package_terminal as pt  # noqa: E402

pin = pt.PYTHON_PINS["windows-x86_64"]
print("пин:", pin["file"])
print("url:", pin["url"])
print("sha256:", pin["sha256"])
print("python-относительный-путь:", pin["python"])

cache = pathlib.Path(tempfile.gettempdir()) / "strata-packaging-cache"
arch = cache / pin["file"].replace("+", "_")
print("каталог кэша:", cache)

if not arch.exists():
    print("кэша нет, пробую скачать (одноразово, ~30 МиБ)")
    try:
        cache.mkdir(parents=True, exist_ok=True)
        part = arch.with_suffix(arch.suffix + ".part")
        urllib.request.urlretrieve(pin["url"], part)
        part.replace(arch)
    except Exception as exc:  # noqa: BLE001
        print("[NOT MEASURED] скачивание не состоялось:", type(exc).__name__, exc)
        sys.exit(2)

size = arch.stat().st_size
got = pt.sha256(arch)
print(f"скачано: {size} Б, sha256 совпал: {got == pin['sha256']}")
if got != pin["sha256"]:
    print("НАХОДКА: пин не сходится")
    sys.exit(1)

n = 0
total = 0
by_top = {}
ext = {}
special = []
with tarfile.open(arch) as tf:
    for m in tf.getmembers():
        if not m.isfile():
            continue
        n += 1
        total += m.size
        parts = m.name.split("/")
        top = "/".join(parts[:2]) if len(parts) > 1 else parts[0]
        by_top[top] = by_top.get(top, 0) + m.size
        e = pathlib.Path(m.name).suffix.lower() or "(без расширения)"
        ext[e] = ext.get(e, 0) + 1
        low = m.name.lower()
        if low.endswith("._pth") or "python.zip" in low or low.endswith("python.exe") \
           or "site-packages" in low and low.endswith("__init__.py"):
            special.append((m.name, m.size))

print(f"файлов: {n}, распаковано: {total} Б ({total/2**20:.1f} МиБ)")
print("крупнейшие две первые папки:")
for k, v in sorted(by_top.items(), key=lambda kv: -kv[1])[:8]:
    print(f"  {k:44s} {v:>12} Б")
print("расширения (топ 12):")
for k, v in sorted(ext.items(), key=lambda kv: -kv[1])[:12]:
    print(f"  {k:24s} {v:>6}")
print("показательные пути:")
for name, sz in special[:12]:
    print(f"  {name:60s} {sz:>10} Б")
pth = [s for s in special if s[0].lower().endswith("._pth")]
print(f"._pth файлов: {len(pth)}  (ноль означает, что PYTHONPATH работает)")
print("ВЕРДИКТ:", "носитель измерен" if n else "пустой архив")
sys.exit(0)
