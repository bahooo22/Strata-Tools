#!/usr/bin/env bash
# Гейты Шага 2 (гейт потолка) быстрыми мерами, с rc сразу за каждой командой.
# Равенство counted == ceiling здесь и есть проверка: до правки тот же вызов
# возвращал 1 на любом ненулевом остатке.
set -u
cd /work || exit 9
for tag in ru uk la eo tlh qya; do
  node script/i18n-freshness.mjs --untranslated "$tag" >/dev/null
  echo "rc[untranslated $tag]=$?"
done
node script/i18n-freshness.mjs --untranslated >/dev/null
echo "rc[gate no tag]=$?"
node script/i18n-freshness.mjs --parity >/dev/null
echo "rc[parity]=$?"
node script/i18n-freshness.mjs --audit >/dev/null
echo "rc[audit]=$?"
python3 -c "import yaml,sys; yaml.safe_load(open('/work/.github/workflows/ci.yml')); print('yaml ok')" 2>&1 | tail -2
echo "rc[yaml]=${PIPESTATUS[0]}"
npx prettier --check app/test/unit/l10n-freshness-test.ts .github/workflows/ci.yml >/dev/null 2>&1
echo "rc[prettier]=$?"
npx markdownlint AGENTS.md docs/fork-localization-progress.md --config .markdownlint.js --rules .markdownlint-rules.js >/dev/null 2>&1
echo "rc[markdownlint]=$?"
npx markdownlint README.md --config .markdownlint.js --rules .markdownlint-rules.js >/dev/null 2>&1
echo "rc[markdownlint readme]=$?"
