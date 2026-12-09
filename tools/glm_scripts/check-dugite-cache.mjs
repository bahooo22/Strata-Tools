// Мерка по плану 14.10 (dugite-кеш). Для каждого файла проверяет, что
//   1) ровно один шаг actions/cache на архив dugite и ровно одна строка
//      DUGITE_CACHE_DIR;
//   2) path кеш-шага и значение переменной совпадают строка в строку
//      ($RUNNER_TEMP и ${{ runner.temp }} — один путь);
//   3) у кеш-шага нет restore-keys;
//   4) ключ точный: hashFiles('app/yarn.lock') + там, где архитектура может
//      различаться, её токен;
//   5) кеш и env идут раньше шага установки зависимостей в том же джобе.
// Кеш-шаг ищется по имени ключа (-dugite-), а не по path: иначе опечатка в
// path (мутация) выводила бы шаг из поля зрения меры, а не ловилась как
// расхождение пути и env. Требование архитектуры берётся из содержания файла
// (inputs.arch у composite, env.ARCH у workflow/джоба), а не из имени файла:
// копия для мутации лежит под другим именем.
// Запуск: MSYS_NO_PATHCONV=1 docker exec -w /work gdlab node \
//   /opt/glm-scripts/check-dugite-cache.mjs <файл ...>

import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'

const yaml = createRequire('/work/package.json')('js-yaml')

// Какой токен архитектуры обязан быть в имени ключа для данного джоба.
function zhdemoPoArh(doc, dzhop, job) {
  if (dzhop === 'composite') return doc.inputs?.arch ? 'inputs.arch' : null
  if (job.env && 'ARCH' in job.env) return 'env.ARCH'
  if (doc.env && 'ARCH' in doc.env) return 'env.ARCH'
  if (job.strategy?.matrix?.arch) return 'matrix.arch'
  return null
}

function dzhoby(doc) {
  if (doc.jobs) return Object.entries(doc.jobs).map(([id, job]) => [id, job])
  if (doc.runs) return [['composite', { steps: doc.runs.steps ?? [] }]]
  return []
}

// $RUNNER_TEMP в echo и ${{ runner.temp }} в with.path — один и тот же путь.
function norm(znachenie) {
  return String(znachenie).replaceAll('$RUNNER_TEMP', '${{ runner.temp }}')
}

function etoUstanovka(shag) {
  const run = shag.run ?? ''
  return /(^|\n) *(yarn(\s+install(\s+--frozen-lockfile)?)?|yarn && exit 0)(\s*$|\n)/.test(
    run
  )
}

let est = 0
for (const path of process.argv.slice(2)) {
  const rezultat = []
  const t = (etap, ok, tekst) => {
    rezultat.push(`${ok ? 'OK  ' : 'BAD '} ${etap}: ${tekst}`)
    if (!ok) est++
  }

  const doc = yaml.load(readFileSync(path, 'utf8'))
  const vsegdaKeshi = []
  const vsegdaEnvy = []
  for (const [dzhop, job] of dzhoby(doc)) {
    const shagi = job.steps ?? []
    let kesh = null
    let env = null
    let ustanovka = null
    shagi.forEach((shag, i) => {
      const uses = shag.uses ?? ''
      const key = String(shag.with?.key ?? '')
      if (uses.startsWith('actions/cache') && key.includes('-dugite-'))
        kesh ??= { i, p: String(shag.with?.path ?? ''), shag, key }
      const sovm = (shag.run ?? '').match(/DUGITE_CACHE_DIR="?([^\s"]+)"?/)
      if (sovm) env ??= { i, znachenie: norm(sovm[1]) }
      if (etoUstanovka(shag)) ustanovka ??= i
    })
    if (kesh) vsegdaKeshi.push({ dzhop, ...kesh })
    if (env) vsegdaEnvy.push({ dzhop, ...env })
    if (!kesh && !env) continue

    t('пара кеш+env в джобе', Boolean(kesh && env), `джоб «${dzhop}»`)
    if (!kesh || !env) continue

    t('путь ↔ env', kesh.p === env.znachenie, `${kesh.p} ↔ ${env.znachenie}`)
    t(
      'без restore-keys',
      kesh.shag.with?.['restore-keys'] === undefined,
      `restore-keys: ${kesh.shag.with?.['restore-keys'] ?? 'нет'}`
    )
    t("ключ по hashFiles('app/yarn.lock')", kesh.key.includes("hashFiles('app/yarn.lock')"), kesh.key)
    const poArh = zhdemoPoArh(doc, dzhop, job)
    t(
      `архитектура в ключе (${poArh ?? 'не нужна'})`,
      poArh === null || kesh.key.includes(poArh),
      kesh.key
    )
    t('установка найдена', ustanovka !== null, `шаг установки: #${ustanovka}`)
    if (ustanovka === null) continue
    t('порядок: кеш до установки', kesh.i < ustanovka, `кеш #${kesh.i} < #${ustanovka}`)
    t('порядок: env до установки', env.i < ustanovka, `env #${env.i} < #${ustanovka}`)
  }
  t('кеш-шагов dugite во всём файле', vsegdaKeshi.length === 1, `найдено ${vsegdaKeshi.length} (нужен 1)`)
  t('строк DUGITE_CACHE_DIR во всём файле', vsegdaEnvy.length === 1, `найдено ${vsegdaEnvy.length} (нужна 1)`)

  console.log(`\n=== ${path}`)
  console.log(rezultat.join('\n'))
}
console.log(est === 0 ? '\nМерка: все проверки зелёные' : `\nМерка: падений ${est}`)
process.exit(est === 0 ? 0 : 1)
