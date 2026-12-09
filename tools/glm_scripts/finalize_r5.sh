set -u
DOCS="C:/Projects/Strata-3060Ti/docs"
OUT="C:/Projects/Strata-3060Ti/tmp/doc-tags-r3"
export SOURCE_DATE_EPOCH=$(cat "$OUT/epoch.txt")
cd "$DOCS" || exit 1
echo "=== живой прогон (общее дерево, только чтение файлов и пересъёмка реестра) ==="
python -X utf8 tag_migrate.py --selftest > "$OUT/r5_selftest.log" 2>&1; echo "rc_selftest=$?"; tail -1 "$OUT/r5_selftest.log"
python -X utf8 tag_migrate.py --write --reset-manual > "$OUT/r5_write.log" 2>&1; echo "rc_write=$?"; tail -3 "$OUT/r5_write.log"
python -X utf8 tag_migrate.py --check > "$OUT/r5_check.log" 2>&1; echo "rc_check=$?"; tail -1 "$OUT/r5_check.log"
python -m pytest tests -q > "$OUT/r5_pytest.log" 2>&1; echo "rc_pytest=$?"; tail -1 "$OUT/r5_pytest.log"
echo "=== сборка патча (5 секций) ==="
git diff --no-color -- build_manifest.py tag_migrate.py article-tags.json article-tags.review.json > "$OUT/PATCH-tags-r3.diff" 2>/dev/null
git -c core.quotepath=false diff --no-index --no-color /dev/null article-tags.manual.json >> "$OUT/PATCH-tags-r3.diff" 2>/dev/null
git diff --no-color -- tag-migration-report.json tag-migration-report.md > "$OUT/PATCH-tags-r3-reports.diff" 2>/dev/null
echo "patch_sections=$(grep -c '^diff --git' "$OUT/PATCH-tags-r3.diff") patch_bytes=$(wc -c < "$OUT/PATCH-tags-r3.diff")"
sha256sum "$OUT/PATCH-tags-r3.diff" | cut -c1-64
echo "=== чистое дерево из канона: применимость и полная цепочка ==="
rm -rf "$OUT/pristine6"; mkdir -p "$OUT/pristine6"
git -c core.autocrlf=false archive HEAD -o "$OUT/head6.tar" && tar --force-local -xf "$OUT/head6.tar" -C "$OUT/pristine6" && rm "$OUT/head6.tar"
cd "$OUT/pristine6" || exit 1
git apply --check -p1 "$OUT/PATCH-tags-r3.diff"; echo "rc_applycheck=$?"
git apply -p1 "$OUT/PATCH-tags-r3.diff"; echo "rc_apply=$?"
python -X utf8 tag_migrate.py --selftest > "$OUT/r5_p_selftest.log" 2>&1; echo "rc_p_selftest=$?"; tail -1 "$OUT/r5_p_selftest.log"
python -X utf8 tag_migrate.py --write --reset-manual > "$OUT/r5_p_write.log" 2>&1; echo "rc_p_write=$?"; tail -3 "$OUT/r5_p_write.log"
python -X utf8 tag_migrate.py --check > "$OUT/r5_p_check.log" 2>&1; echo "rc_p_check=$?"; tail -1 "$OUT/r5_p_check.log"
python -X utf8 build_manifest.py > "$OUT/r5_p_rebuild.log" 2>&1; echo "rc_p_rebuild=$?"
python -X utf8 build_manifest.py --check > "$OUT/r5_p_payload.log" 2>&1; echo "rc_p_payload=$?"; grep -E "PAYLOAD OK|CHECK FAILED|документов в data.js" "$OUT/r5_p_payload.log" | tail -3
python -m pytest tests -q > "$OUT/r5_p_pytest.log" 2>&1; echo "rc_p_pytest=$?"; tail -1 "$OUT/r5_p_pytest.log"
echo "=== побайтовая сверка pristine6 против канона ==="
for f in tag_migrate.py article-tags.json article-tags.review.json article-tags.manual.json; do
  p=$(sha256sum "$f" | cut -c1-64); c=$(sha256sum "$DOCS/$f" | cut -c1-64)
  echo "$f pristine=${p:0:16} canon=${c:0:16} same=$([ "$p" = "$c" ] && echo YES || echo NO)"
done
