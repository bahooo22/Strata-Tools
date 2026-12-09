#!/usr/bin/env bash
# Гейты комплекта share-bundle (09.11.2026): тесты обоих наборов, dry-run, отказы, «dry-run ничего не пишет».
# Ни сборки, ни GPU, ни сети. Каталог гейта уникален по PID, старые не удаляются.
set -u
ENG="/c/Projects/Strata-3060Ti/engine"
TMP="E:/tmp/sharebundle-gate-$$"
mkdir -p "$TMP/build" "$TMP/empty"
: > "$TMP/build/strata.exe"
cd "$ENG" || exit 9
run() { echo "== $*"; "$@"; echo "rc=$?"; echo; }
run python -m unittest tools.test_make_share_bundle
run python -m unittest tools.test_setup_build_archs
run python packaging/make_share_bundle.py --build "$TMP/build" --archs 120 --cuda 13 \
    --platform windows-x86_64 --version 0.1.45 --out "$TMP/FEED" --keys "$TMP/keys" --dry-run
run python packaging/make_share_bundle.py --build "$TMP/build" --archs 120 --cuda 12 \
    --version 0.1.45 --out "$TMP/FEED" --keys "$TMP/keys" --dry-run
run python packaging/make_share_bundle.py --build "$TMP/build" --cuda 13 \
    --version 0.1.45 --out "$TMP/FEED" --keys "$TMP/keys" --dry-run
run python packaging/make_share_bundle.py --build "$TMP/empty" --archs 120 \
    --version 0.1.45 --out "$TMP/FEED" --keys "$TMP/keys" --dry-run
echo "== FEED после dry-run (ожидается «не создан»):"
if [ -e "$TMP/FEED" ]; then echo "FEED СОЗДАН - это дефект dry-run"; else echo "FEED не создан - ок"; fi
echo
echo "== мерка утечек:"
ls tools/scan_leaks.py 2>&1 || true
ls packaging/scan_leaks.py 2>&1 || true
