#!/usr/bin/env bash
# Пересъём меры качества раскладки по эталонному корпусу. Лог — в каталог сеанса, rc — наружу.
# Вызов: labelcheck_2026-11-11.sh [метка-лога]
set -u
LABEL="${1:-run}"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd C:/Projects/Strata-3060Ti || exit 2
# Отдельный префлайт: без него синтаксическая ошибка читалась бы как «мера не прошла».
python -m py_compile docs/inbox_autopilot.py || { echo "COMPILE FAIL"; exit 3; }
python docs/inbox_autopilot.py --labelcheck "$OUT/label-corpus.json" > "$OUT/labelcheck-$LABEL.log" 2>&1
RC=$?
echo "rc=$RC лог: labelcheck-$LABEL.log"
head -3 "$OUT/labelcheck-$LABEL.log"
exit $RC
