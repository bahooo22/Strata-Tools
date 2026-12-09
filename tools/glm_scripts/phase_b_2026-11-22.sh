#!/usr/bin/env bash
# Порядок фазы B мержа 3.7.0: префлайт -> контейнер -> доставка мер -> npm ci -> все меры.
#
# Зачем отдельный носитель: тяжёлые прогоны живут только в контейнере `gdlab` (на хосте любой
# тест падает `TransformError: You installed esbuild for another platform`), а состоят они из
# трёх чужих носителей - `tools/i18n-lab/lab.sh`, `gdlab-sync.sh` и `gate_l10n_2026_11-14.sh`.
# Порядок между ними и условие входа держались в голове: `lab.sh up` пересоздаёт контейнер и
# обнуляет `/opt`, поэтому пропущенный синк даёт красный прогон не дерева, а мер. Здесь тот же
# порядок одним прогоном, и ни одной новой меры.
#
# Использование:
#   bash phase_b_2026-11-22.sh --check      только префлайт, ничего не меняет
#   bash phase_b_2026-11-22.sh --selftest   проверка собственных решений на синтетическом входе
#   bash phase_b_2026-11-22.sh --up         lab.sh up + gdlab-sync.sh (пересоздаёт контейнер)
#   bash phase_b_2026-11-22.sh --run        gate ci + gate all в журнал сессии
#
# Docker Desktop этот скрипт НЕ запускает: решение поднять демон остаётся за человеком, при
# недоступном демоне `--check` краснеет и `--run` отказывается начаться.
#
# MERGE_BASE - ревизия дерева ДО мержа, её читает режим `resolv` гейта; для мержа 3.7.0 это
# d215cb8055. Перед следующим мержем база обязана быть переснята, иначе мера сравнивает
# дерево с самим собой и всегда зелёная.

set -uo pipefail

REPO=${REPO:-/e/eXample/Documents/Source/Github/Fork/github_desktop_bahooo}
GLM=${GLM:-/e/eXample/Documents/Source/Github/_work_with_llm/glm}
LAB="$REPO/tools/i18n-lab/lab.sh"
SYNC="$GLM/scripts/gdlab-sync.sh"
GATE="$GLM/scripts/gate_l10n_2026_11-14.sh"
LOG_DIR="$GLM/2026-11-22_session"
CONTAINER=${CONTAINER:-gdlab}
MERGE_BASE=${MERGE_BASE:-d215cb8055}

# Меры, которые гейт вызывает из контейнера: если хотя бы одна лежит в /opt прежней копией,
# зелёная строка прогона враньё, а не результат.
BEARERS=(
  ready_group_gap_2026-11-22.py
  doc_line_refs_scan_2026-11-22.py
  fork_merge_anchor_scan_2026-11-22.py
  gate_l10n_2026_11-14.sh
)

# Вердикт по одной паре «что сейчас / что нужно». Печатает метку, а возвращает код - чтобы
# `--check` собрал ВСЕ находки за прогон, а не упал на первой.
verdict() {
  local label="$1" rc="$2" now="$3" need="$4"
  if [ "$rc" -eq 0 ]; then
    printf 'OK   %-22s %s\n' "$label" "$now"
  else
    printf 'FAIL %-22s %s (нужно: %s)\n' "$label" "$now" "$need"
  fi
  return "$rc"
}

# Сравнение отпечатка хоста с полем хеша из `sha256sum` контейнера. Три исхода обязательны:
# совпало (0), разошлось (1), контейнер молчит (2 - «мера не снята»: файла нет или `/opt`
# не доставлен). Точное равенство, а не вхождение подстроки: усечённый хеш не должен
# читаться как совпадение.
digest_verdict() {
  local host="$1" container="$2"
  if [ -z "$container" ]; then
    echo 2
  elif [ "$container" = "$host" ]; then
    echo 0
  else
    echo 1
  fi
}

host_digest() {
  (cd "$GLM/scripts" && sha256sum "$1" 2>/dev/null | cut -d' ' -f1)
}

check() {
  local bad=0 r
  docker info >/dev/null 2>&1
  r=$?
  [ $r -eq 0 ] || { verdict docker "$r" "демон недоступен" "поднять Docker Desktop"; bad=1; }
  if [ $r -ne 0 ]; then
    echo "проверки контейнера пропущены - без демона они ничего не значат"
    return 1
  fi
  printf 'OK   %-22s демон отвечает\n' docker

  if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "$CONTAINER"; then
    printf 'OK   %-22s запущен\n' "$CONTAINER"
  else
    verdict container 1 "нет в docker ps" "bash \$LAB up, затем --up для доставки мер"
    bad=1
  fi

  if [ -n "$(git -C "$REPO" rev-parse --verify --quiet "${MERGE_BASE}^{commit}")" ]; then
    printf 'OK   %-22s %s существует\n' merge-base "$MERGE_BASE"
  else
    verdict merge-base 1 "ревизии $MERGE_BASE нет" "переснять базу = rev дерева до мержа"
    bad=1
  fi

  if [ -z "$(git -C "$REPO" status --porcelain 2>/dev/null)" ]; then
    printf 'OK   %-22s чисто\n' worktree
  else
    verdict worktree 1 "есть незакоммиченное" "свои правки закоммитить, чужие - назвать"
    bad=1
  fi

  if [ $bad -ne 0 ]; then
    echo "итог: прогон не начнётся, сначала закрой FAIL-строки"
    return 1
  fi

  local out h v
  for f in "${BEARERS[@]}"; do
    out=$(docker exec "$CONTAINER" sha256sum "/opt/glm-scripts/$f" 2>/dev/null | cut -d' ' -f1)
    h=$(host_digest "$f")
    v=$(digest_verdict "$h" "$out")
    case "$v" in
      0) printf 'OK   %-22s отпечаток совпал\n' "мера:$f" ;;
      1) verdict "мера:$f" 1 "отпечаток отличается от хоста" "bash \$SYNC"
         bad=1 ;;
      2) verdict "мера:$f" 1 "в /opt файла нет" "bash \$SYNC (пересозданный контейнер)"
         bad=1 ;;
    esac
  done
  [ $bad -eq 0 ] && echo "итог: префлайт зелёный, можно --run" || echo "итог: меры в контейнере неактуальны"
  return $bad
}

up() {
  bash "$LAB" up || return 1
  MSYS_NO_PATHCONV=1 bash "$SYNC"
}

run() {
  check || { echo "префлайт красный - прогон не запущен"; return 1; }
  local log="$LOG_DIR/phaseB-$(date +%Y%m%d-%H%M).log"
  echo "журнал: $log"
  MERGE_BASE="$MERGE_BASE" bash "$GATE" ci 2>&1 | tee "$log"
  MERGE_BASE="$MERGE_BASE" bash "$GATE" all 2>&1 | tee -a "$log"
  echo "итог прогона - строки RC(<мера>) в $log; у всего носителя один код на всё, по нему вердикта нет"
}

selftest() {
  local bad=0
  # 1. Совпадение: поле хеша из контейнера равно отпечатку хоста.
  if [ "$(digest_verdict 1111 1111)" != 0 ]; then
    echo "SELFTEST FAIL: совпадение прочитано как различие"; bad=1
  fi
  # 2. Различие.
  if [ "$(digest_verdict 1111 2222)" != 1 ]; then
    echo "SELFTEST FAIL: разница прочитана не как различие"; bad=1
  fi
  # 3. Контейнер молчит: это «мера не снята», а не «всё совпало».
  if [ "$(digest_verdict 1111 "")" != 2 ]; then
    echo "SELFTEST FAIL: пустой вход прочитан как совпадение"; bad=1
  fi
  # 4. Усечённый отпечаток не обязан считаться совпадением.
  if [ "$(digest_verdict 1111 111)" != 1 ]; then
    echo "SELFTEST FAIL: усечённый отпечаток прочитан как совпадение"; bad=1
  fi
  # 5. Отпечатки берутся из реальных файлов, а не из воздуха: пустой список - провал меры.
  local n=0 f
  for f in "${BEARERS[@]}"; do
    [ -n "$(host_digest "$f")" ] && n=$((n + 1))
  done
  if [ "$n" -ne "${#BEARERS[@]}" ]; then
    echo "SELFTEST FAIL: $n из ${#BEARERS[@]} мер читаются с хоста, остальное путь неверный"; bad=1
  fi
  [ $bad -eq 0 ] && echo "SELFTEST PASS" || echo "SELFTEST FAIL"
  return $bad
}

case "${1:-}" in
  --check) check ;;
  --selftest) selftest ;;
  --up) up ;;
  --run) run ;;
  *) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
