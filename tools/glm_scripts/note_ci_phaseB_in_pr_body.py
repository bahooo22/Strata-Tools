import io
import sys

PATH = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/pr-body-upstream-sync-1126.md"

RU_OLD = """ни один не прогонялся ни разу. Также не сняты
`npm run lint:src`
целиком, `npm run l10n:bundles` и GUI-приёмка. Стенд в контейнере в этом цикле не поднимался, поэтому
зелёного прогона типов и тестов нет: хостовый `tsc` на этом дереве ничего не доказывает до `npm ci`."""

RU_NEW = """ни один не прогонялся ни разу. Не сняты `npm run l10n:bundles` (такого шага в CI нет) и GUI-приёмка;
стенд в контейнере в этом цикле не поднимался, поэтому своего зелёного тип-гейта на хосте нет:
хостовый `tsc` на этом дереве ничего не доказывает до `npm ci`.

Часть фазы B закрыта прогоном CI на том же коммите (снимок 27.11 в 00:26 по `get_check_runs`):
`Lint` — success, то есть `npm run lint` (prettier по глобам и ESLint с `--rulesdir ./eslint-rules`),
`npm run validate-changelog` и гейт `npm run l10n:untranslated` зелёные на свежей установке
зависимостей; `CodeQL` и `CodeQL-Build` — success; `E2E Smoke Windows x64` — success, и он первым делом
выполняет `npm run build:prod` (`ci.yml:396`), значит типы и продакшн-компиляция на этом дереве
проходят. На момент снимка ещё шли `Windows x64` и `Windows arm64` — в них `npm run test:unit`
(`ci.yml:269`) и `npm run test:script` (`:271`), то есть приёмка `fork-changelog-test.ts`,
`menu-test.ts` и шести файлов, которые принёс мерж."""

EN_OLD = """`npm run lint:src` as a whole,
`npm run l10n:bundles` and GUI acceptance are also missing. The container lab was not started in this
cycle, so there is no green type-check or test run: the host `tsc` proves nothing on this tree until
`npm ci` has been performed."""

EN_NEW = """`npm run l10n:bundles` (CI has no such step) and GUI acceptance are also
missing; the container lab was not started in this cycle, so there is no green type-check of my own on
the host: the host `tsc` proves nothing on this tree until `npm ci` has been performed.

Part of phase B is closed by the CI run on the same commit (snapshot 27.11 at 00:26 via
`get_check_runs`): `Lint` is green, so `npm run lint` (prettier over the source globs plus ESLint with
`--rulesdir ./eslint-rules`), `npm run validate-changelog` and the `npm run l10n:untranslated` gate pass
on a fresh dependency install; `CodeQL` and `CodeQL-Build` are green; `E2E Smoke Windows x64` is green
and it starts with `npm run build:prod` (`ci.yml:396`), so the types and the production compile do pass
on this tree. Still running at the snapshot: `Windows x64` and `Windows arm64`, which carry
`npm run test:unit` (`ci.yml:269`) and `npm run test:script` (`:271`) — the acceptance of
`fork-changelog-test.ts`, `menu-test.ts` and the six files the merge brought."""


def main():
    with io.open(PATH, encoding="utf-8", newline="") as handle:
        text = handle.read()
    if "get_check_runs" in text:
        print("блок CI уже вставлен")
        return 0
    for old, new in ((RU_OLD, RU_NEW), (EN_OLD, EN_NEW)):
        found = text.count(old)
        if found != 1:
            raise SystemExit("якорь найден %d раз(а): %r" % (found, old[:48]))
        text = text.replace(old, new)
    with io.open(PATH, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    print("OK: оба блока заменены, байт %d" % len(text.encode("utf-8")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
