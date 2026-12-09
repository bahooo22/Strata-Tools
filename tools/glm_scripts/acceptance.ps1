# Приёмка перестроенной цепочки: дерево против страховки, doc-only позиции, FF, numstat каждого коммита.
$ErrorActionPreference = 'Stop'
cd 'E:\eXample\Documents\Source\Github\BaHooo.ReSharper.LanguagePack.ru'
$out = New-Object System.Collections.Generic.List[string]
$safe = 'backup/pre-doc-fold-2026-11-05'
$treeDiff = @(git diff --numstat "$safe" HEAD)
$out.Add("дерево: строк numstat против $safe = $($treeDiff.Count)")
foreach ($l in $treeDiff) { $out.Add("   $l") }
$dirty = @(git status --porcelain)
$out.Add("рабочее дерево: изменений = $($dirty.Count)")
foreach ($d in $dirty) { $out.Add("   $d") }
$out.Add("незапушенное: origin/main = $(git rev-parse --short origin/main) | main = $(git rev-parse --short main) | rev-list = $(git rev-list --count origin/main..main)")
foreach ($c in @(git rev-list origin/main..main)) {
    $short = git rev-parse --short $c
    $files = @(git show --numstat --format= $c)
    $subjects = @(git show -s --format=%s $c)
    $docOnly = $true
    foreach ($f in $files) {
        $name = ($f -split "`t")[2]
        if ($name -notin 'README.md', 'README.en.md', 'TODO.md') { $docOnly = $false }
    }
    $out.Add("$short : файлов $($files.Count) | doc-only = $docOnly | $($subjects[0])")
    foreach ($f in $files) { $out.Add("     $f") }
}
$ff = @(git merge-base --is-ancestor origin/main main; $LASTEXITCODE)
$out.Add("FF возможен (exit 0 = да): $ff")
[System.IO.File]::WriteAllText('E:\Temp\todo-05-11\acceptance.txt', ($out -join "`r`n"), (New-Object System.Text.UTF8Encoding($false)))
Write-Output "строк: $($out.Count)"
