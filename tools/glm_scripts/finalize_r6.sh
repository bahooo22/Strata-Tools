set -u
DOCS="C:/Projects/Strata-3060Ti/docs"
OUT="C:/Projects/Strata-3060Ti/tmp/doc-tags-r3"
export SOURCE_DATE_EPOCH=$(cat "$OUT/epoch.txt")
echo "=== A. живые гейты ==="
cd "$DOCS" || exit 1
python -X utf8 tag_migrate.py --selftest > "$OUT/r6_selftest.log" 2>&1; echo "rc_selftest=$?"; tail -2 "$OUT/r6_selftest.log"
python -X utf8 tag_migrate.py --write --reset-manual > "$OUT/r6_write.log" 2>&1; echo "rc_write=$?"; tail -3 "$OUT/r6_write.log"
python -X utf8 tag_migrate.py --check > "$OUT/r6_check.log" 2>&1; echo "rc_check=$?"; tail -1 "$OUT/r6_check.log"
python -m pytest tests -q > "$OUT/r6_pytest.log" 2>&1; echo "rc_pytest=$?"; tail -1 "$OUT/r6_pytest.log"
echo "sha канона:"; python -c "
import hashlib
for f in ['tag_migrate.py','build_manifest.py','article-tags.json','article-tags.review.json','article-tags.manual.json']:
    b=open('$DOCS/'+f,'rb').read(); print(' ', f, len(b), hashlib.sha256(b).hexdigest())"
echo "=== B. патч (5 секций) ==="
git diff --no-color -- build_manifest.py tag_migrate.py article-tags.json article-tags.review.json > "$OUT/PATCH-tags-r3.diff" 2>/dev/null
git -c core.quotepath=false diff --no-index --no-color /dev/null article-tags.manual.json >> "$OUT/PATCH-tags-r3.diff" 2>/dev/null
git diff --no-color -- tag-migration-report.json tag-migration-report.md > "$OUT/PATCH-tags-r3-reports.diff" 2>/dev/null
echo "patch_sections=$(grep -c '^diff --git' "$OUT/PATCH-tags-r3.diff") patch_bytes=$(wc -c < "$OUT/PATCH-tags-r3.diff")"
sha256sum "$OUT/PATCH-tags-r3.diff" | cut -c1-64
echo "=== C. самодостаточное дерево с соседями ==="
rm -rf "$OUT/full7"; mkdir -p "$OUT/full7/docs"
git -c core.autocrlf=false archive HEAD -o "$OUT/head7.tar" && tar --force-local -xf "$OUT/head7.tar" -C "$OUT/full7/docs" && rm "$OUT/head7.tar"
cd "$OUT/full7/docs" || exit 1
git apply --check -p1 "$OUT/PATCH-tags-r3.diff"; echo "rc_applycheck=$?"
git apply -p1 "$OUT/PATCH-tags-r3.diff"; echo "rc_apply=$?"
python - <<'EOF'
import os, re, shutil
docs = os.getcwd(); root = os.path.dirname(docs); live = r"C:/Projects/Strata-3060Ti"
paths = re.findall(r'path: "(\.\./[^"]+)"', open('manifest.js', encoding='utf-8').read())
n = miss = 0
for rel in sorted(set(paths)):
    src = os.path.normpath(os.path.join(live, 'docs', rel))
    dst = os.path.normpath(os.path.join(root, rel[3:]))
    if not os.path.isfile(src): miss += 1; continue
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst); n += 1
print('соседей в manifest.js: %d уникальных, скопировано %d, не найдено %d' % (len(set(paths)), n, miss))
EOF
echo "=== D. цепочка в full7 ==="
python -X utf8 build_manifest.py > ../r7_rebuild.log 2>&1; echo "rc_rebuild=$?"
python -X utf8 build_manifest.py --check > ../r7_payload.log 2>&1; echo "rc_payload=$?"; grep -E "PAYLOAD OK|CHECK FAILED|документов в data.js" ../r7_payload.log | tail -3
python -X utf8 tag_migrate.py --selftest > ../r7_selftest.log 2>&1; echo "rc_p_selftest=$?"; tail -1 ../r7_selftest.log
python -X utf8 tag_migrate.py --write --reset-manual > ../r7_write.log 2>&1; echo "rc_p_write=$?"; tail -3 ../r7_write.log
python -X utf8 tag_migrate.py --check > ../r7_check.log 2>&1; echo "rc_p_check=$?"; tail -1 ../r7_check.log
python -X utf8 build_manifest.py --check > ../r7_payload2.log 2>&1; echo "rc_payload2=$?"; grep -E "PAYLOAD OK|CHECK FAILED" ../r7_payload2.log | tail -1
python -m pytest tests -q > ../r7_pytest.log 2>&1; echo "rc_p_pytest=$?"; tail -1 ../r7_pytest.log
echo "=== E. побайтовая сверка full7 против канона ==="
python -c "
import hashlib, os
DOCS=r'$DOCS'
for f in ['tag_migrate.py','build_manifest.py','article-tags.json','article-tags.review.json','article-tags.manual.json']:
    a=hashlib.sha256(open(f,'rb').read()).hexdigest(); b=hashlib.sha256(open(os.path.join(DOCS,f),'rb').read()).hexdigest()
    print(' ', f, a[:16], 'same=' + ('YES' if a==b else 'NO'))"
