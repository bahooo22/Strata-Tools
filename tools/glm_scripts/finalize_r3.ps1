$ErrorActionPreference = "Continue"
$docs = "C:/Projects/Strata-3060Ti/docs"
$out  = "C:/Projects/Strata-3060Ti/tmp/doc-tags-r3"
$env:SOURCE_DATE_EPOCH = (Get-Content "$out/epoch.txt").Trim()
Set-Location $docs

python -X utf8 tag_migrate.py --selftest > "$out/selftest_r3b.log" 2>&1
"rc_selftest=$LASTEXITCODE"
Get-Content "$out/selftest_r3b.log" -Tail 2

python -X utf8 tag_migrate.py --write --reset-manual > "$out/write_r3b.log" 2>&1
"rc_write=$LASTEXITCODE"
Get-Content "$out/write_r3b.log" -Tail 3

python -X utf8 tag_migrate.py --check > "$out/check_r3b.log" 2>&1
"rc_check=$LASTEXITCODE"
Get-Content "$out/check_r3b.log" -Tail 2

python -m pytest tests -q > "$out/pytest_r3b.log" 2>&1
"rc_pytest=$LASTEXITCODE"
Get-Content "$out/pytest_r3b.log" -Tail 2

git diff --no-color -- tag_migrate.py article-tags.json article-tags.review.json > "$out/PATCH-tags-r3.diff" 2>$null
git -c core.quotepath=false diff --no-index --no-color /dev/null article-tags.manual.json >> "$out/PATCH-tags-r3.diff" 2>$null
git diff --no-color -- tag-migration-report.json tag-migration-report.md > "$out/PATCH-tags-r3-reports.diff" 2>$null
"patch_sections=" + (Select-String -Path "$out/PATCH-tags-r3.diff" -Pattern "^diff --git").Count
"patch_bytes=" + (Get-Item "$out/PATCH-tags-r3.diff").Length

if (Test-Path "$out/pristine2") { Remove-Item -Recurse -Force "$out/pristine2" }
New-Item -ItemType Directory -Path "$out/pristine2" | Out-Null
git archive HEAD -o "$out/head.tar"
tar -xf "$out/head.tar" -C "$out/pristine2"
Set-Location "$out/pristine2"
git apply --check -p1 "$out/PATCH-tags-r3.diff"
"rc_pristine_applycheck=$LASTEXITCODE"
git apply -p1 "$out/PATCH-tags-r3.diff"
"rc_pristine_apply=$LASTEXITCODE"
python -X utf8 tag_migrate.py --write --reset-manual > "$out/pristine_write.log" 2>&1
"rc_pristine_write=$LASTEXITCODE"
Get-Content "$out/pristine_write.log" -Tail 3
python -X utf8 tag_migrate.py --check > "$out/pristine_check.log" 2>&1
"rc_pristine_check=$LASTEXITCODE"
Get-Content "$out/pristine_check.log" -Tail 1
"--- sha pristine vs canon ---"
foreach ($f in "article-tags.json", "article-tags.review.json", "article-tags.manual.json") {
    $p = (Get-FileHash "$out/pristine2/$f" -Algorithm SHA256).Hash.ToLower()
    $c = (Get-FileHash "$docs/$f" -Algorithm SHA256).Hash.ToLower()
    "$f pristine=$p canon=$c same=$($p -eq $c)"
}
"--- payload gate (pristine) ---"
python -X utf8 build_manifest.py --check > "$out/payload_pristine.log" 2>&1
"rc_payload=$LASTEXITCODE"
Get-Content "$out/payload_pristine.log" -Tail 4
