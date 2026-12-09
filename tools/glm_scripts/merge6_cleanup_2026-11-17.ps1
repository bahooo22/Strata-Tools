<#



.SYNOPSIS



    Шаг 6-7 плана northern-forest-tench: вливание непокрытого по содержимому, вычистка пустых



    мержей, чистка веток и деревьев, сборка готовых серверов в bin\.



.DESCRIPTION



    Режимы (по одному прогону на режим, идемпотентные по состоянию refs):



      -Preflight  только чтение: снимок refs + пересъём решающих мер; расхождение = отказ



      -Capture    .patch моих коммитов удаляемых веток, патчи несущих родителей, теги-страховки



      -Excise     вычистка четырёх пустых мержей (engine - сброс, llama - commit-tree с теми же деревьями)



      -Merge      вливание шести позиций (engine - 4, llama - 2), staging без коммита



      -Apply      снос двух деревьев, перевод llama-kit на detached HEAD, шесть удалённых голов, strata\



      -Verify     снимок refs после, fsck, число удалённых refs и освобождённых байтов



      -Bin        сборка обеих ног с новых голов и укладка готовых серверов в bin\



.NOTES



    Пуши и force-push вне области скрипта. Коды возврата: 0 - режим выполнен, 1 - расхождение меры,



    2 - неверный вход.



#>



[CmdletBinding()]



param(



    [switch]$Preflight,



    [switch]$Capture,



    [switch]$Excise,



    [switch]$Merge,



    [switch]$Apply,



    [switch]$Verify,



    [switch]$Bin,



    [string]$BinOut = "C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-merge",



    [string]$LlamaBuildDir = "F:\tmp\merge-build-llama",



    [string]$StrataBuildDir = "C:\Projects\Strata-3060Ti\engine\build-kit-portable",
    [string]$CudaKit = "F:\CUDA\cuda-13.3",
    [string]$GgmlDirKit = "C:\Projects\Strata-3060Ti\engine\third_party\strata-llama",
    [string]$VsKit = "F:\Program Files\Microsoft Visual Studio\18\Professional"



)







$ErrorActionPreference = "Stop"



$OutputEncoding = [System.Text.Encoding]::UTF8



[Console]::OutputEncoding = [System.Text.Encoding]::UTF8







$STAND  = "C:\Projects\Strata-3060Ti"



$ENGINE = Join-Path $STAND "engine"



$LL     = Join-Path $STAND "llama.cpp"



$KIT    = Join-Path $STAND "llama-kit"



$LMAST  = Join-Path $STAND "llama-master"



$LL3CF  = Join-Path $STAND "llama-3cf"



$HAR    = Join-Path $STAND "harness"



$UNL    = Join-Path $STAND "unlock"



$STRATA = Join-Path $STAND "strata"



$BINDIR    = Join-Path $STAND "bin"



$GLM    = "E:\eXample\Documents\Source\Github\_work_with_llm\glm"



$SESS   = Join-Path $GLM "2026-11-17_session"



$BRDIR  = Join-Path $SESS "branches-2026-11-17"



$DAY    = "2026-11-17"







# Константы, измеренные 17.11 и зафиксированные в плане.



$ENG_MAIN_TIP   = "ad6796a77"   #engine сейчас



$ENG_CLEAN      = "9c2761a8d"   #несущий коммит вместо двух пустых мержей



$ENG_MERGES     = @("548f1249c", "ad6796a77")



$LMA_TIP        = "38e21fa70"   #master сейчас



$LMA_MERGES     = @("2d59c3cd3", "13a3b80c7")



$LMA_TAIL       = @{ "b2c7263c3" = @("032cfaa97", "4df3f2959");



                    "38e21fa70" = @("b2c7263c3n", "72b8ab156") }



$CARRIERS       = @{ engine = @("e74ccf1e7", "0f37b86e1"); llama = @("3429a4569", "a0039832b") }



$GGML_PIN       = "3cf03257f"



$REVERT         = "d9eed0832"



$DEL_HEADS      = @{ engine = @("pr-fa-mma", "pr-super-chunk", "f-rel-next");



                    llama  = @("bench-3060ti", "kit-all-sync", "pr-h2d-event-lifetime") }



$MY_AUTHOR      = "BaHooo"



$EXPECTED_PATCHES = @{ "pr-fa-mma" = 5; "pr-super-chunk" = 4; "bench-3060ti" = 13;



                       "pr-h2d-event-lifetime" = 8 }



# Шесть позиций вливания.



$ENG_DOCS = @("docs/research/MEASUREMENTS_2026-11-08.md", "docs/research/VRAM_HEADROOM.md",



              "docs/research/VRAM_HEADROOM.ru.md")



$ENG_FA_SRC = "docs/research/fa-attention.md"   # в main



$ENG_FA_BR  = "docs/research/FA_ATTENTION.md" # то же содержательное на ветке (верхний регистр)



$ENG_FA_RU = "docs/research/fa-attention.ru.md"  # RU-двойник: чинится теми же двумя токенами, на ветке его нет



$LMA_LOCAL  = @("LOCAL.ru.md", "LOCAL.en.md")







$script:Fails = @()







function Say([string]$m) { Write-Host $m }



function Head([string]$m) { Write-Host ""; Write-Host "=== $m ===" }



function Chk([string]$name, $got, $want) {



    $g = if ($null -eq $got) { "<пусто>" } else { [string]$got }



    $w = if ($null -eq $want) { "<пусто>" } else { [string]$want }



    if ($g -eq $w) { Say ("  PASS {0}: {1}" -f $name, $g) }



    else { Say ("  FAIL {0}: получено [{1}],按计划 [{2}]" -f $name, $g, $w); $script:Fails += $name }



}



function Tok([string]$s) {



    # git-аргументы надо передавать списком: одной строкой PowerShell отправляет их одним параметром.



    $r = [System.Collections.Generic.List[string]]::new()



    foreach ($m in [regex]::Matches($s, "'[^']*'|`"[^`"]*`"|\S+")) {



        $v = $m.Value



        if ($v.Length -gt 1 -and (($v[0] -eq "'" -and $v[-1] -eq "'") -or ($v[0] -eq '"' -and $v[-1] -eq '"'))) {



            $v = $v.Substring(1, $v.Length - 2)



        }



        [void]$r.Add($v)



    }



    return ,$r



}



function GitS([string]$repo, [string]$fmt, [bool]$out) {



    $t = Tok $fmt



    $o = & git -C $repo @t 2>&1



    if ($LASTEXITCODE -ne 0) { return "GITERR:$($o -join ' ')" }



    if ($out) { return (($o | Select-Object -First 1) -join '').Trim() }



    return ($o -join "`n")



}



function HitCount([string]$repo, [string]$ref, [string]$needle, [string]$limit = "") {



    # git grep при нуле совпадений возвращает rc=1 и пустой вывод: это ноль, а не отказ меры.



    $a = @("grep", "-l", "-F", "-e", $needle, $ref)



    if ($limit) { $a += @("--", $limit) }



    $o = & git -C $repo @a 2>&1



    if ($LASTEXITCODE -eq 1) { return 0 }



    if ($LASTEXITCODE -ne 0) { return -1 }



    return @($o | Where-Object { $_ -ne "" }).Count



}



function RepoHead([string]$repo) { GitS $repo "rev-parse --abbrev-ref HEAD" $true }



function BlobOf([string]$repo, [string]$ref, [string]$path) {



    $o = & git -C $repo rev-parse "$ref`:$path" 2>&1



    if ($LASTEXITCODE -ne 0) { return "" }



    return ($o | Select-Object -First 1).Trim()



}



function TreeOf([string]$repo, [string]$ref) { GitS $repo "rev-parse $ref^{tree}" $true }



function ParentsOf([string]$repo, [string]$ref) {



    $line = GitS $repo "rev-list --parents -n1 $ref" $true



    if ($line -like "GITERR*") { return @() }



    return @($line -split ' ')[1..99] | Where-Object { $_ }



}



function Count([string]$s) { @($s -split "`n" | Where-Object { $_ -ne '' }).Count }



function ShortOf([string]$repo, [string]$ref) { GitS $repo "rev-parse --short=9 $ref" $true }







# - - - - - - - - - - - - - - - - - - - - - - - - - - - - PREFLIGHT - - - - - - - - - - - - - - -



function Do-Preflight {



    Head "Preflight: снимок refs"



    New-Item -ItemType Directory -Force -Path $SESS | Out-Null



    $snap = Join-Path $SESS "refs-before-$DAY.txt"



    $lines = @()



    foreach ($r in @($ENGINE, $LL, $HAR, $UNL)) {



        $lines += "-- $r"



        $lines += (& git -C $r for-each-ref --format='%(refname) %(objectname:short)' refs/heads refs/tags 2>&1)



    }



    $lines += "-- worktree list (llama)"; $lines += (& git -C $LL worktree list 2>&1)



    $lines += "-- worktree list (engine)"; $lines += (& git -C $ENGINE worktree list 2>&1)



    Set-Content -LiteralPath $snap -Value $lines -Encoding utf8



    Say "  запись: $snap ($((Get-Item $snap).Length) Б)"







    Head "Preflight: чистота деревьев и stash"



    foreach ($r in @($ENGINE, $LL, $KIT, $LMAST, $LL3CF, $HAR, $UNL)) {



        $d = Count (GitS $r "status --porcelain" $false)



        $s = Count (GitS $r "stash list" $false)



        Chk ("грязные файлы " + (Split-Path $r -Leaf)) $d 0



        Chk ("stash " + (Split-Path $r -Leaf)) $s 0



    }







    Head "Preflight: головы"



    Chk "engine main" (ShortOf $ENGINE "refs/heads/main") $ENG_MAIN_TIP



    Chk "llama master" (ShortOf $LL "refs/heads/master") $LMA_TIP



    Chk "голов engine" (Count (GitS $ENGINE "for-each-ref refs/heads" $false)) 4



    Chk "голов llama" (Count (GitS $LL "for-each-ref refs/heads" $false)) 4



    Chk "HEAD engine" (RepoHead $ENGINE) "main"



    Chk "HEAD llama.cpp" (RepoHead $LL) "bench-3060ti"



    Chk "HEAD llama-master" (RepoHead $LMAST) "master"







    Head "Preflight: пустые мержи (дерево == дерево первого родителя)"



    foreach ($m in $ENG_MERGES) {



        Chk ("engine pustoi merzh $m") (TreeOf $ENGINE $m) (TreeOf $ENGINE "$m^1")



    }



    foreach ($m in $LMA_MERGES) {



        Chk ("llama pusto merzh $m") (TreeOf $LL $m) (TreeOf $LL "$m^1")



    }



    Chk "engine: дерево main == дерево $ENG_CLEAN" (TreeOf $ENGINE "refs/heads/main") (TreeOf $ENGINE $ENG_CLEAN)







    Head "Preflight: топология хвоста llama master"



    Chk "b2c7263c3 p1" (ParentsOf $LL "b2c7263c3")[0] "13a3b80c73375c92e71901a033aa5d6d7688537e"



    Chk "13a3b80c7 p1" ((ParentsOf $LL "13a3b80c7")[0]).Substring(0,9) "2d59c3cd3"



    Chk "2d59c3cd3 p1" ((ParentsOf $LL "2d59c3cd3")[0]).Substring(0,9) "032cfaa97"



    Chk "38e21fa70 p2" ((ParentsOf $LL "38e21fa70")[1]).Substring(0,9) "72b8ab156"



    Chk "b2c7263c3 p2" ((ParentsOf $LL "b2c7263c3")[1]).Substring(0,9) "4df3f2959"







    Head "Preflight: шесть позиций вливания отсутствуют в головах"



    foreach ($p in $ENG_DOCS) { Chk "engine main нет $p" (BlobOf $ENGINE "refs/heads/main" $p) "" }



    Chk "llama master нет LOCAL.ru.md" (BlobOf $LL "refs/heads/master" $LMA_LOCAL[0]) ""



    Chk "llama master нет LOCAL.en.md" (BlobOf $LL "refs/heads/master" $LMA_LOCAL[1]) ""



    $n = Count (GitS $ENGINE "show $ENG_MAIN_TIP`:$ENG_FA_SRC" $false)



    Say "  строк в main:$ENG_FA_SRC = $n"



    $fa_main = (& git -C $ENGINE show "refs/heads/main:$ENG_FA_SRC" 2>&1) -join "`n"



    $fa_br   = (& git -C $ENGINE show "refs/heads/pr-fa-mma:$ENG_FA_BR" 2>&1) -join "`n"



    $diffLines = @(Compare-Object ($fa_main -split "`n") ($fa_br -split "`n") |



                  Where-Object { $_.InputObject.Trim() -ne '' })



    Chk "fa-attention: различающихся непустых строк" $diffLines.Count 2







    Head "Preflight: принятый код уже в головах (мера 6 выборочно)"



    Chk "main: файлов с mma.m16n8k16" (HitCount $ENGINE "refs/heads/main" "mma.m16n8k16") 6



    Chk "main: файлов с xsuper" (HitCount $ENGINE "refs/heads/main" "xsuper") 4



    Chk "main: файлов с super-chunk" (HitCount $ENGINE "refs/heads/main" "super-chunk") 34



    Chk "main: q36_fa.cuh непустой блоб" ([bool](BlobOf $ENGINE "refs/heads/main" "src/qwen35/q36_fa.cuh")) $true



    Chk "master llama-mmap == после реверта" (BlobOf $LL "refs/heads/master" "src/llama-mmap.cpp") `



        (BlobOf $LL $REVERT "src/llama-mmap.cpp")



    Chk "master test upload-stream непустой" ([string](BlobOf $LL "refs/heads/master" "tests/test-cuda-upload-stream.cpp").Length) 40



    Chk "master: файлов с trace_bytes" (HitCount $LL "refs/heads/master" "trace_bytes") 1



    $tb = @(& git -C $LL grep -c -F -e 'trace_bytes' refs/heads/master -- src/llama-context.cpp 2>&1)



    Chk "master: строк с trace_bytes в llama-context.cpp" (($tb[0] -split ':')[-1]) "4"







    Head "Preflight: машинные пути (мера 3)"



    Chk "E:\tmp в bench-3060ti (файлов)" (HitCount $LL "refs/heads/bench-3060ti" "E:\tmp") 2



    Chk "D:\Strata в master (файлов)" (HitCount $LL "refs/heads/master" "D:\Strata") 0



    Chk "F:\tmp в master (файлов)" (HitCount $LL "refs/heads/master" "F:\tmp") 0



    Chk "C:\Projects в master (файлов)" (HitCount $LL "refs/heads/master" "C:\Projects") 0







    Head "Preflight: носитель путей сборки"



    $bdPath = "E:\tmp\grid16\build-dir.txt"



    if (Test-Path $bdPath) { Say ("  " + ((Get-Content $bdPath) -join ' | ')) }



    else { Chk "build-dir.txt" "нет файла" "есть" }







    Head "Preflight: нумерация индексов docs/research"



    foreach ($ix in @("docs/research/README.md", "docs/research/README.ru.md")) {



        $t = (& git -C $ENGINE show "refs/heads/main:$ix" 2>&1) -join "`n"



    $nl = @($t -split "`n").Count



        $lk = (@([regex]::Matches($t, '\]\([^)]*\.md\)')).Count)



        $want = if ($ix -like "*ru.md") { 31 } else { 33 }



        Chk ("$ix : ссылок на .md") $lk 15



        Chk ("$ix : строк (эталон wc -l") $nl $want



    }







    Head "Preflight: живость серверов"



    $procs = @(Get-Process -Name "strata*", "llama-server*" -ErrorAction SilentlyContinue)



    Chk "процессов страта/llama-server" $procs.Count 0







    if ($script:Fails.Count) { Say ("ИТОГ: расхождений " + $script:Fails.Count); exit 1 }



    Say "ИТОГ: Preflight зелёный."



}







# - - - - - - - - - - - - - - - - - - - - - - - - - - - - - CAPTURE - - - - - - - - - - - - - - -



function Do-Capture {



    Head "Capture: патчи и теги-страховки"



    foreach ($d in @((Join-Path $BRDIR "engine"), (Join-Path $BRDIR "llama"), (Join-Path $BRDIR "carriers"))) {



        New-Item -ItemType Directory -Force -Path $d | Out-Null



    }



    $plan = @(



        @{ repo = $ENGINE; name = "engine"; br = "pr-fa-mma"; rng = "main..pr-fa-mma" },



        @{ repo = $ENGINE; name = "engine"; br = "pr-super-chunk"; rng = "main..pr-super-chunk" },



        @{ repo = $LL; name = "llama"; br = "bench-3060ti"; rng = "master..bench-3060ti" },



        @{ repo = $LL; name = "llama"; br = "pr-h2d-event-lifetime"; rng = "master..pr-h2d-event-lifetime" }



    )



    $man = @()



    foreach ($p in $plan) {



        $out = Join-Path $BRDIR (Join-Path $p.name $p.br)



        New-Item -ItemType Directory -Force -Path $out | Out-Null



        $o = & git -C $p.repo format-patch $p.rng --author=$MY_AUTHOR -o $out 2>&1



        if ($LASTEXITCODE -ne 0) { Chk ("format-patch " + $p.br) "GITERR: $($o -join ' ')" "ok" ; continue }



        $mine = @(& git -C $p.repo log --format='%h' "$($p.rng)" --author=$MY_AUTHOR 2>&1)



        $files = @(Get-ChildItem $out -Filter *.patch -ErrorAction SilentlyContinue)



        Chk ("патчей " + $p.br) $files.Count $EXPECTED_PATCHES[$p.br]



        Chk ("патчей " + $p.br + " == моих коммитов") $files.Count $mine.Count



        Say ("  " + $p.br + ": моих коммитов в диапазоне " + $mine.Count + ", файлов .patch " + $files.Count)



        $man += ("{0}/{1}: патчей {2}, коммитов {3}" -f $p.name, $p.br, $files.Count, $mine.Count)



    }



    # Теги-страховки на шесть удаляемых голов + main/master + ggml-пин.



    foreach ($b in $DEL_HEADS.engine) { & git -C $ENGINE tag -f "backup/$b-$DAY" "refs/heads/$b" 2>&1 | Out-Null }



    foreach ($b in $DEL_HEADS.llama)  { & git -C $LL tag -f "backup/$b-$DAY" "refs/heads/$b" 2>&1 | Out-Null }



    & git -C $ENGINE tag -f "backup/engine-main-$DAY" "refs/heads/main" 2>&1 | Out-Null



    & git -C $LL tag -f "backup/llama-master-$DAY" "refs/heads/master" 2>&1 | Out-Null



    & git -C $LL tag -f "backup/ggml-pin-$DAY" $GGML_PIN 2>&1 | Out-Null



    # Мера структурная: нужные имена против фактических (теги прежних прогонов остаются в наборе).



    $haveEng = @(& git -C $ENGINE for-each-ref --format='%(refname:short)' refs/tags/backup 2>&1)



    $haveLma = @(& git -C $LL     for-each-ref --format='%(refname:short)' refs/tags/backup 2>&1)



    $needEng = @($DEL_HEADS.engine | ForEach-Object { "backup/$_-$DAY" }) + @("backup/engine-main-$DAY")



    $needLma = @($DEL_HEADS.llama  | ForEach-Object { "backup/$_-$DAY" }) + @("backup/llama-master-$DAY", "backup/ggml-pin-$DAY")



    Chk "engine: все теги-страховки этого дня" @($needEng | Where-Object { $haveEng -contains $_ }).Count $needEng.Count



    Chk "llama: все теги-страховки этого дня" @($needLma | Where-Object { $haveLma -contains $_ }).Count $needLma.Count



    Say ("  всего backup-тегов: engine " + $haveEng.Count + ", llama " + $haveLma.Count + " (включая прежние прогоны)")







    Head "Capture: патчи несущих родителей и реверта"



    foreach ($c in $CARRIERS.engine) {



        & cmd /c "git -C ""$ENGINE"" format-patch -1 $c -o ""$(Join-Path $BRDIR 'carriers')""" >NUL 2>&1



    }



    foreach ($c in $CARRIERS.llama) {



        & cmd /c "git -C ""$LL"" format-patch -1 $c -o ""$(Join-Path $BRDIR 'carriers')""" >NUL 2>&1



    }



    & cmd /c "git -C ""$LL"" format-patch -1 $REVERT -o ""$(Join-Path $BRDIR 'carriers')""" >NUL 2>&1



    Chk "файлов в carriers" @(Get-ChildItem (Join-Path $BRDIR "carriers") -Filter *.patch).Count 5



    $man | ForEach-Object { Say ("  " + $_) }



    Set-Content -LiteralPath (Join-Path $SESS "capture-manifest-$DAY.txt") -Value $man -Encoding utf8



    if ($script:Fails.Count) { Say ("ИТОГ: расхождений " + $script:Fails.Count); exit 1 }



    Say "ИТОГ: Capture зелёный."



}







# - - - - - - - - - - - - - - - - - - - - - - - - - - - - - EXCISE - - - - - - - - - - - - - - - -



function Do-Excise {



    Head "Excise: engine"



    $cur = ShortOf $ENGINE "refs/heads/main"



    if ($cur -eq (ShortOf $ENGINE $ENG_CLEAN)) {



        Say "  уже вычищено: main == $ENG_CLEAN, пропуск"



    } else {



        Chk "дерево main == дерево $ENG_CLEAN" (TreeOf $ENGINE "refs/heads/main") (TreeOf $ENGINE $ENG_CLEAN)



        if ($script:Fails.Count) { Say "  ОТКАЗ: дерево не совпало, update-ref не выполнен"; exit 1 }



        $o = & git -C $ENGINE update-ref refs/heads/main $ENG_CLEAN 2>&1



        Say "  update-ref: $($o -join ' ')"



        Chk "после: main" (ShortOf $ENGINE "refs/heads/main") (ShortOf $ENGINE $ENG_CLEAN)



    }







    Head "Excise: llama (пересборка хвоста commit-tree)"



    $tip = ShortOf $LL "refs/heads/master"



    $isAnc = @($LMA_MERGES | Where-Object {



        & git -C $LL merge-base --is-ancestor $_ refs/heads/master 2>&1 | Out-Null



        $LASTEXITCODE -eq 0



    })



    if ($isAnc.Count -eq 0) { Say "  уже вычищено: ни одного из мержей в истории master, пропуск"; $isAnc = @() }



    else {



        # новый хвост: b2c7263c3' = (032cfaa97 + 4df3f2959), 38e21fa70' = (b2c7263c3' + 72b8ab156)



        $newPrev = ""



        foreach ($c in @("b2c7263c3", "38e21fa70")) {



            $parents = $LMA_TAIL[$c] | ForEach-Object { if ($_ -eq "b2c7263c3n") { $newPrev } else { $_ } }



            $meta = & git -C $LL log -1 --format='%an%x1f%ae%x1f%aI%x1f%cn%x1f%ce%x1f%cI%x1f%B' $c 2>&1



            $txt = ($meta -join "`n")



            $f = $txt -split "`u{001f}"



            $msgFile = Join-Path $env:TEMP ("excise-msg-$c.txt")



            Set-Content -LiteralPath $msgFile -Value $f[6] -Encoding utf8NoBOM



            $env:GIT_AUTHOR_NAME = $f[0]; $env:GIT_AUTHOR_EMAIL = $f[1]; $env:GIT_AUTHOR_DATE = $f[2]



            $env:GIT_COMMITTER_NAME = $f[3]; $env:GIT_COMMITTER_EMAIL = $f[4]; $env:GIT_COMMITTER_DATE = $f[5]



            $argsGit = @("commit-tree", (TreeOf $LL $c), "-F", $msgFile)



            foreach ($p in $parents) { $argsGit += @("-p", $p) }



            $nh = & git -C $LL @argsGit 2>&1



            if ($LASTEXITCODE -ne 0) { Say "  ОТКАЗ commit-tree $c : $($nh -join ' ')"; exit 1 }



            $nh = ($nh | Select-Object -First 1).Trim()



            Say ("  $c -> " + $nh.Substring(0,9) + "  (родители: " + ($parents -join ', ') + ")")



            Chk ("дерево сохранено для $c") (TreeOf $LL $nh) (TreeOf $LL $c)



            $newPrev = $nh



        }



        Remove-Item Env:GIT_AUTHOR_NAME, Env:GIT_AUTHOR_EMAIL, Env:GIT_AUTHOR_DATE,



                     Env:GIT_COMMITTER_NAME, Env:GIT_COMMITTER_EMAIL, Env:GIT_COMMITTER_DATE -ErrorAction SilentlyContinue



        $o = & git -C $LL update-ref refs/heads/master $newPrev 2>&1



        Say "  update-ref master: $($o -join ' ')"



        Chk "diff master против backup пуст (строк)" (Count (GitS $LL "diff refs/heads/master backup/llama-master-$DAY" $false)) 0



        Say ("  было $tip -> стало " + (ShortOf $LL "refs/heads/master"))



    }



    if ($script:Fails.Count) { Say ("ИТОГ: расхождений " + $script:Fails.Count); exit 1 }



    Say "ИТОГ: Excise зелёный. Публикация - только force-push пользователем."



}







# - - - - - - - - - - - - - - - - - - - - - - - - - - - - - MERGE - - - - - - - - - - - - - - - -



function Write-Blob([string]$repo, [string]$refPath, [string]$dest) {



    # git show печатает байты блоба; перенаправление через cmd сохраняет их без перекодировки.



    if (Test-Path $dest) { Remove-Item $dest -Force }



    & cmd /c "git -C ""$repo"" show ""$refPath"" > ""$dest""" >NUL 2>&1



    return (Test-Path $dest)



}



function Do-Merge {



    Head "Merge: engine - три docs + fa-attention"



    $tmp = Join-Path $env:TEMP "merge-engine"



    New-Item -ItemType Directory -Force -Path $tmp | Out-Null



    foreach ($p in $ENG_DOCS) {



        $leaf = Split-Path $p -Leaf



        if (-not (Write-Blob $ENGINE "backup/pr-fa-mma-$DAY`:$p" (Join-Path $tmp $leaf))) {



            Chk "извлечение $p" "нет" "да"



        }



    }



    if (-not (Write-Blob $ENGINE "backup/pr-fa-mma-$DAY`:$ENG_FA_BR" (Join-Path $tmp "fa-attention.md"))) {



        Chk "извлечение fa-attention" "нет" "да"



    }



    foreach ($p in $ENG_DOCS) {



        $leaf = Split-Path $p -Leaf



        $dst = Join-Path $ENGINE $p



        Copy-Item -LiteralPath (Join-Path $tmp $leaf) -Destination $dst -Force



        & git -C $ENGINE add -- $p 2>&1 | Out-Null



        Chk ("add " + $leaf) ($LASTEXITCODE -eq 0) $true



    }



    $dst = Join-Path $ENGINE $ENG_FA_SRC



    Copy-Item -LiteralPath (Join-Path $tmp "fa-attention.md") -Destination $dst -Force



    & git -C $ENGINE add -- $ENG_FA_SRC 2>&1 | Out-Null



    Chk "add fa-attention.md" ($LASTEXITCODE -eq 0) $true



    # RU-двойник: на ветке его нет, поэтому правка ровно тех же двух токенов. Вычитание идёт из



    # блоба main сырыми байтами, чтобы кодировка и переносы строки не изменились нигде, кроме строки 4.



    $ruTmp = Join-Path $tmp "fa-attention.ru.head.md"



    if (-not (Write-Blob $ENGINE "refs/heads/main:$ENG_FA_RU" $ruTmp)) { Chk "главная версия RU-двойника прочитана" "нет" "да" }



    else {



        $bytes = [System.IO.File]::ReadAllBytes($ruTmp)



        $ru = [System.Text.Encoding]::UTF8.GetString($bytes)



        $ruNew = ($ru -replace '(?<!pr-)fa-mma', 'pr-fa-mma').Replace('8ee1f346', '54828c7efb')



        [System.IO.File]::WriteAllBytes((Join-Path $ENGINE $ENG_FA_RU),



            [System.Text.Encoding]::UTF8.GetBytes($ruNew))



        & git -C $ENGINE add -- $ENG_FA_RU 2>&1 | Out-Null



        Chk "add fa-attention.ru.md" ($LASTEXITCODE -eq 0) $true



        $ns = ((& git -C $ENGINE diff --cached --numstat -- $ENG_FA_RU 2>&1) -join '') -split "`t"



        Say ("  numstat RU-двойника: +" + $ns[0] + "/-" + $ns[1])



        Chk "RU-двойник изменён ровно на одну строку" ($ns[0] + "/" + $ns[1]) "1/1"



        $ruFile = Join-Path $ENGINE $ENG_FA_RU



        Chk "RU-двойник: строк с новой базой 54828c7efb" @((Select-String -LiteralPath $ruFile -SimpleMatch -CaseSensitive -Pattern '54828c7efb')).Count 1



        Chk "RU-двойник: строк со старой базой 8ee1f346" @((Select-String -LiteralPath $ruFile -SimpleMatch -CaseSensitive -Pattern '8ee1f346')).Count 0



        Chk "RU-двойник: имён ветки без pr-" @((Select-String -LiteralPath $ruFile -CaseSensitive -Pattern '(?<!pr-)fa-mma').Count) 0



    }



    Say "  состояние индекса (engine):"



    & git -C $ENGINE status --porcelain -- $ENG_FA_SRC $ENG_FA_RU $ENG_DOCS



    Say "  numstat:"



    & git -C $ENGINE diff --cached --numstat -- $ENG_FA_SRC $ENG_FA_RU $ENG_DOCS







    Head "Merge: llama - пара LOCAL.*.md"



    $tmp2 = Join-Path $env:TEMP "merge-llama"



    New-Item -ItemType Directory -Force -Path $tmp2 | Out-Null



    foreach ($p in $LMA_LOCAL) {



        if (-not (Write-Blob $LL "backup/bench-3060ti-$DAY`:$p" (Join-Path $tmp2 $p))) {



            Chk "извлечение $p" "нет" "да"



        }



        Copy-Item -LiteralPath (Join-Path $tmp2 $p) -Destination (Join-Path $LMAST $p) -Force



        & git -C $LMAST add -- $p 2>&1 | Out-Null



        Chk ("add " + $p) ($LASTEXITCODE -eq 0) $true



        Chk ("побайтово = блоб ветки: $p") (BlobOf $LMAST ":$p") (BlobOf $LL "backup/bench-3060ti-$DAY`:$p")



    }



    Say "  состояние индекса (llama-master):"



    & git -C $LMAST status --porcelain -- $LMA_LOCAL



    Say "  numstat:"



    & git -C $LMAST diff --cached --numstat -- $LMA_LOCAL



    if ($script:Fails.Count) { Say ("ИТОГ: расхождений " + $script:Fails.Count); exit 1 }



    Say "ИТОГ: Merge зелёный. Индексы docs/research правятся отдельно, коммит - по ритуалу."



}







# - - - - - - - - - - - - - - - - - - - - - - - - - - - - - APPLY - - - - - - - - - - - - - - - -



function Do-Apply {



    Head "Apply: освобождённое место до"



    $sizes = @{}



    foreach ($d in @($LMAST, $LL3CF)) {



        $b = (& cmd /c "du -sb ""$d"" 2>NUL") -split "`t"



        $sizes[$d] = if ($b.Count -ge 2) { [long]($b[0] -replace '\D','') } else { 0 }



        Say ("  " + $d + " = " + $sizes[$d] + " Б")



    }



    $totalFreed = 0



    foreach ($v in $sizes.Values) { $totalFreed += $v }







    Head "Apply: снос деревьев"



    foreach ($d in @($LMAST, $LL3CF)) {



        $o = & git -C $LL worktree remove $d 2>&1



        Say ("  worktree remove " + (Split-Path $d -Leaf) + ": " + ($o -join ' '))



        Chk ("дерево снесено: " + (Split-Path $d -Leaf)) (Test-Path $d) $false



    }



    Head "Apply: головы деревьев"



    $o = & git -C $KIT checkout --detach c5645b4a6 2>&1



    Say ("  llama-kit detached: " + (($o | Select-Object -First 2) -join ' / '))



    Chk "HEAD llama-kit" (RepoHead $KIT) "HEAD"



    $o = & git -C $LL checkout master 2>&1



    Say ("  llama.cpp -> master: " + (($o | Select-Object -First 2) -join ' / '))



    Chk "HEAD llama.cpp" (RepoHead $LL) "master"







    Head "Apply: удаление голов"



    foreach ($b in $DEL_HEADS.engine) {



        $o = & git -C $ENGINE branch -D $b 2>&1



        Say ("  engine " + $b + ": " + ($o -join ' '))



    }



    foreach ($b in $DEL_HEADS.llama) {



        $o = & git -C $LL branch -D $b 2>&1



        Say ("  llama " + $b + ": " + ($o -join ' '))



    }



    Chk "осталось голов engine" (Count (GitS $ENGINE "for-each-ref refs/heads" $false)) 1



    Chk "осталось голов llama" (Count (GitS $LL "for-each-ref refs/heads" $false)) 1



    Chk "engine голова" (@(& git -C $ENGINE for-each-ref --format="%(refname:short)" refs/heads 2>&1) -join ',') "main"



    Chk "llama голова" (@(& git -C $LL for-each-ref --format="%(refname:short)" refs/heads 2>&1) -join ',') "master"







    Head "Apply: след отменённого клона"



    if (Test-Path $STRATA) {



        $n = @(Get-ChildItem $STRATA -Recurse -Force -ErrorAction SilentlyContinue).Count



        if ($n -eq 0) {



            Remove-Item $STRATA -Force



            Chk "strata\ удалён" (Test-Path $STRATA) $false



        } else { Say "  ОТКАЗ: в strata\ $n записей, каталог не тронут"; $script:Fails += "strata" }



    }



    Say ("  освобождено байтов: " + $totalFreed)



    if ($script:Fails.Count) { Say ("ИТОГ: расхождений " + $script:Fails.Count); exit 1 }



    Say "ИТОГ: Apply зелёный."



}







# - - - - - - - - - - - - - - - - - - - - - - - - - - - - - VERIFY - - - - - - - - - - - - - - - -



function Do-Verify {



    Head "Verify: refs после"



    New-Item -ItemType Directory -Force -Path $SESS | Out-Null



    $snap = Join-Path $SESS "refs-after-$DAY.txt"



    $lines = @()



    foreach ($r in @($ENGINE, $LL, $HAR, $UNL)) {



        $lines += "-- $r"



        $lines += (& git -C $r for-each-ref --format='%(refname) %(objectname:short)' refs/heads refs/tags 2>&1)



    }



    $lines += "-- worktree list (llama)"; $lines += (& git -C $LL worktree list 2>&1)



    Set-Content -LiteralPath $snap -Value $lines -Encoding utf8



    Say "  запись: $snap"



    $before = @(Get-Content (Join-Path $SESS "refs-before-$DAY.txt"))



    $after = @(Get-Content $snap)



    $hb = @($before | Where-Object { $_ -like "refs/heads/*" })



    $ha = @($after  | Where-Object { $_ -like "refs/heads/*" })



    Chk "удалено голов" ($hb.Count - $ha.Count) 6



    Head "Verify: головы и деревья"



    Chk "engine worktrees" (Count (GitS $ENGINE "worktree list" $false)) 1



    Chk "llama worktrees" (Count (GitS $LL "worktree list" $false)) 2



    foreach ($p in @($LMAST, $LL3CF, $STRATA)) { Chk ("нет каталога " + (Split-Path $p -Leaf)) (Test-Path $p) $false }



    Chk "KIT HEAD" (GitS $KIT "rev-parse HEAD" $true).Substring(0,9) "c5645b4a6"



    Head "Verify: влитое на месте"



    foreach ($p in $ENG_DOCS) { Chk ("vlito " + (Split-Path $p -Leaf)) ([bool](BlobOf $ENGINE "refs/heads/main" $p)) $true }







    foreach ($p in $LMA_LOCAL) { Chk ("vlito " + $p) ([bool](BlobOf $LL "refs/heads/master" $p)) $true }



    $faMain = BlobOf $ENGINE "refs/heads/main" $ENG_FA_SRC



    $faBr   = BlobOf $ENGINE "backup/pr-fa-mma-$DAY" $ENG_FA_BR



    Chk "fa-attention.md = блоб ветки (побайтово)" ($faMain -ne "" -and $faMain -eq $faBr) $true



    $ruNow = BlobOf $ENGINE "refs/heads/main" $ENG_FA_RU



    $ruOld = BlobOf $ENGINE $ENG_MAIN_TIP $ENG_FA_RU



    Chk "fa-attention.ru.md изменён относительно прежней головы" ($ruNow -ne "" -and $ruNow -ne $ruOld) $true



    Head "Verify: мержи с пустым numstat"



    foreach ($r in @($ENGINE, $LL)) {



        $leaf = Split-Path $r -Leaf



        $ms = @(& git -C $r log --first-parent --merges --format='%h' "HEAD~14..HEAD" 2>&1)



        $empty = @($ms | Where-Object { (Count (GitS $r "show --numstat --format= $_" $false)) -eq 0 })



        # Из четырёх названных мержей ни один не должен остаться в первой родительской цепочке.



        $named = @($ENG_MERGES + $LMA_MERGES | Where-Object {



            @(& git -C $r rev-list --first-parent "HEAD~14..HEAD" 2>&1) -contains (& git -C $r rev-parse $_ 2>&1) })



        Chk ($leaf + ": названных пустых мержей в цепочке") $named.Count 0



        Say ("  " + $leaf + ": мержей в последних 14 = " + $ms.Count + ", пустых = " + $empty.Count +



             " (" + ($empty -join ', ') + ")")



    }



    Head "Verify: покрытие удалённых голов и dangling-объекты"



    $SNAP = @(Get-Content (Join-Path $SESS "refs-before-$DAY.txt"))



    # Измеренные исключения: содержимое этих висящих коммитов в голове отсутствует осознанно.



    $ALLOW = @{



        'ee5431497' = 'WIP decode-optim: маркеров kv_dot_multi/kMaxGQA нет ни в голове, ни в удалённых головах'



        '0a0bbf674' = 'GDN RG=16: константы kGdnRowGroups в голове нет, форма GDN теперь S=128 RG=4 RPG=32 (q36_engine.cu:890)'



        'd60a28359' = 'FA live anchors: строка базы перезаписана влитой позицией 4, getenv амеднут в q36_engine.cu:2350' }



    foreach ($cfg in @(@{ p = $ENGINE; key = 'engine'; head = 'refs/heads/main' },



                       @{ p = $LL;     key = 'llama';  head = 'refs/heads/master' })) {



        $r = $cfg.p; $leaf = Split-Path $r -Leaf



        $from = [Array]::IndexOf($SNAP, "-- $r")



        $tipOf = @{}



        if ($from -ge 0) {



            foreach ($l in $SNAP[($from + 1)..($SNAP.Count - 1)]) {



                if ($l -like '-- *') { break }



                if ($l -like 'refs/heads/*') { $t = $l -split ' '; $tipOf[($t[0] -replace 'refs/heads/', '')] = $t[1] }



            }



        }



        Chk ("$leaf`: секция снимка refs найдена") ($from -ge 0) $true



        # (а) тег-страховка каждой удалённой головы указывает ровно на голову домига



        foreach ($b in $DEL_HEADS[$cfg.key]) {



            $tagObj = ((& git -C $r rev-parse "refs/tags/backup/$b-$DAY^{commit}" 2>&1) -join '')



            Chk ("$leaf`: backup/$b = голова снимка ($($tipOf[$b]))") ($tagObj -like "$($tipOf[$b])*") $true   # снимок хранит сокращённые хеши



        }



        # (б) классификация висящих коммитов



        $dc = @(& git -C $r fsck --no-reflogs 2>&1 | Where-Object { $_ -like 'dangling commit *' } |



                ForEach-Object { ($_ -split ' ')[2] })



        $mine = @($dc | Where-Object { ((& git -C $r log -1 --format='%an' $_ 2>&1) -join '') -eq $MY_AUTHOR })



        $stash = @(); $rest = @()



        foreach ($c in $mine) {



            $s = ((& git -C $r log -1 --format='%s' $c 2>&1) -join '')



            if ($s -match '^(On |WIP on |index on )|^# This is a combination') { $stash += $c } else { $rest += $c }



        }



        $pidSet = @{}



        foreach ($l in @(& git -C $r log -p --author=$MY_AUTHOR $cfg.head 2>&1 | & git patch-id --stable 2>&1)) {



            $t = ($l -split ' '); if ($t[0] -match '^[0-9a-f]{40}$') { $pidSet[$t[0]] = 1 } }



        $subjSet = @{}



        foreach ($s in @(& git -C $r log --author=$MY_AUTHOR --format='%s' $cfg.head 2>&1)) { $subjSet[$s] = 1 }



        $nPid = 0; $nSubj = 0; $nLine = 0; $bad = @()



        foreach ($c in $rest) {



            $sh = ((& git -C $r log -1 --format='%h' $c 2>&1) -join '')



            $s  = ((& git -C $r log -1 --format='%s' $c 2>&1) -join '')



            $p  = ((@(& git -C $r show $c 2>&1 | & git patch-id --stable 2>&1)[0]) -split ' ')[0]



            if ($p -and $pidSet.ContainsKey($p)) { $nPid++; continue }



            if ($subjSet.ContainsKey($s)) { $nSubj++; continue }



            $add = @(& git -C $r show -U0 --format= $c 2>&1 | Where-Object { $_ -like '+*' } |



                     Where-Object { $_ -notmatch '^\+\+\+' -and $_ -notmatch '^\+\+ ' } |



                     ForEach-Object { $_.Substring(1).Trim() } | Where-Object { $_.Length -gt 25 })



            $miss = 0



            foreach ($ln in $add) {



                if (-not @(& git -C $r grep -c -F -e $ln $cfg.head 2>&1 | Where-Object { $_ -match ':\d+$' }).Count) { $miss++ }



            }



            $cov = if ($add.Count) { [math]::Round(100.0 * ($add.Count - $miss) / $add.Count, 1) } else { 100.0 }



            if ($cov -ge 80.0) { $nLine++; Say ("    покрыт строками " + $cov + "%: " + $sh + " " + $s.Substring(0, [Math]::Min(60, $s.Length))) }



            elseif ($ALLOW.ContainsKey($sh)) { Say ("    принятый остаток " + $sh + " покрытие " + $cov + "% :: " + $ALLOW[$sh]) }



            else { $bad += $sh; Say ("    ПОТЕРЯ " + $sh + " покрытие " + $cov + "% :: " + $s) }



        }



        Say ("  " + $leaf + ": висящих коммитов " + $dc.Count + " (чужих " + ($dc.Count - $mine.Count) +



             ", моих " + $mine.Count + "); из моих: stash/rebase " + $stash.Count +



             ", patch-id в голове " + $nPid + ", тот же subject " + $nSubj + ", строками " + $nLine +



             ", принятый остаток " + ($rest.Count - $nPid - $nSubj - $nLine) + ")")



        Chk ("$leaf`: висящих коммитов с непокрытым содержимым") $bad.Count 0



    }



    if ($script:Fails.Count) { Say ("ИТОГ: расхождений " + $script:Fails.Count); exit 1 }



    Say "ИТОГ: Verify зелёный."



}







# - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - BIN - - - - - - - - - - - - - - -



function Do-Bin {



    Head "Bin: префлайт окна компиляции"



    $procs = @(Get-Process -Name "strata*", "llama-server*" -ErrorAction SilentlyContinue)



    Chk "процессов серверов" $procs.Count 0



    Chk "HEAD llama.cpp" (RepoHead $LL) "master"



    Chk "HEAD engine" (RepoHead $ENGINE) "main"



    Chk "грязных llama.cpp" (Count (GitS $LL "status --porcelain" $false)) 0



    Chk "грязных engine" (Count (GitS $ENGINE "status --porcelain" $false)) 0



    if ($script:Fails.Count) { Say "  ОТКАЗ: префлайт окна не зелёный, сборка не начата"; exit 1 }



    Say ("  сборка: build_kit.ps1 -Engines strata,llama ; Out=" + $BinOut)



    Say ("  StrataSrc=" + $ENGINE + "  StrataBuildDir=" + $StrataBuildDir)



    Say ("  LlamaSrc=" + $LL + "  LlamaBuildDir=" + $LlamaBuildDir)
    Say ("  GgmlDir=" + $GgmlDirKit + " (ggml-пин CI 3cf03257f, с ним собирается strata-нога)")



    # Штатный носитель - engine/packaging/kit/ci/build_kit.ps1 (тот же вход, что живой прогон
    # sync14 17.11 и CI kit-release.yml); меры пишутся в объединённый build-measure.json.
    $bk = Join-Path $ENGINE "packaging\kit\ci\build_kit.ps1"
    Chk "носитель сборки есть" (Test-Path $bk) $true
    Chk "q2_k mmq-инстанс в ggml-дереве strata-llama (пин CI 3cf03257f)" `
        (Test-Path (Join-Path $GgmlDirKit "ggml\src\ggml-cuda\template-instances\mmq-instance-q2_k.cu")) $true
    # Мера совместимости API: engine main вызывает mul_mat_q_case<type> с одним параметром,
    # а апстримные #31084 и #32392 ввели второй (ggml_prec prec_src1). Если в ggml-дереве
    # prec_src1 есть - strata-нога падает на mmq_nvfp4_w4a4.cu(46) (замер 17.11 14:40, rc=2).
    $mmqCuh = Join-Path $GgmlDirKit "ggml\src\ggml-cuda\mmq.cuh"
    Chk "в ggml-дереве нет prec_src1 (API согласован с engine)" `
        (@(@(Get-Content $mmqCuh -Encoding UTF8 | Select-String -SimpleMatch "prec_src1").Count) -join "") "0"
    $bkArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $bk,
        '-StrataSrc', $ENGINE, '-StrataBuildDir', $StrataBuildDir,
        '-LlamaSrc', $LL, '-LlamaBuildDir', $LlamaBuildDir,
        '-GgmlDir', $GgmlDirKit, '-Cuda', $CudaKit, '-Vs', $VsKit,
        '-Out', $BinOut, '-Engines', 'strata;llama', '-Arch', '86;89;120')
    New-Item -ItemType Directory -Force -Path $BinOut | Out-Null
    $blog = Join-Path $BinOut "console.log"
    $t0 = Get-Date
    & pwsh @bkArgs *>&1 | ForEach-Object { "$_" } | Out-File -FilePath $blog -Encoding utf8
    $rc = $LASTEXITCODE
    Say ("  build_kit rc=" + $rc + " за " + [math]::Round(((Get-Date) - $t0).TotalSeconds, 1) +
         " с; лог " + $blog)
    if ($rc -ne 0) {
        Get-Content $blog -Encoding UTF8 | Select-Object -Last 14 | ForEach-Object { Say ("  | " + $_) }
        exit 1
    }
    Head "Bin: мера сборки - носитель коммита и время ног"
    $mPath = Join-Path $BinOut "build-measure.json"
    Chk "объединённый build-measure.json" (Test-Path $mPath) $true
    if (Test-Path $mPath) {
        $M = (Get-Content $mPath -Raw -Encoding UTF8) | ConvertFrom-Json
        foreach ($e in @('strata', 'llama')) {
            $me = $M.engines.$e
            $want = if ($e -eq 'strata') { (GitS $ENGINE "rev-parse --short HEAD" $true) } else { (GitS $LL "rev-parse --short HEAD" $true) }
            $br   = if ($e -eq 'strata') { 'main' } else { 'master' }
            Say ("  {0,-7} branch={1} commit={2} dirty={3} build_s={4} ({5}) dir={6}" -f `
                    $e, $me.branch, $me.commit, $me.dirty_paths, $me.build_s, $me.build_kind, $me.build_dir)
            Chk ("$e`: commit меры = HEAD головы") ("$($me.commit)" -like "*$want") $true
            Chk ("$e`: branch меры = $br") ("$($me.branch)") $br
            Chk ("$e`: dirty_paths меры") ([int]$me.dirty_paths) 0
        }
    }



    if ($rc -ne 0) { exit 1 }







    Head "Bin: укладка 14 файлов в bin\"



    New-Item -ItemType Directory -Force -Path $BINDIR | Out-Null



    $SB = $StrataBuildDir



    $LB = Join-Path $LlamaBuildDir "bin"



    $set = [ordered]@{



        "strata.exe"          = Join-Path $SB "strata.exe"



        "strata-q36.exe"      = Join-Path $SB "strata-q36.exe"



        "strata_kq.dll"       = Join-Path $SB "strata_kq.dll"



        "llama-server.exe"    = Join-Path $LB "llama-server.exe"



        "llama-server-impl.dll" = Join-Path $LB "llama-server-impl.dll"



        "llama.dll"           = Join-Path $LB "llama.dll"



        "llama-common.dll"    = Join-Path $LB "llama-common.dll"



        "mtmd.dll"            = Join-Path $LB "mtmd.dll"



        "ggml.dll"            = Join-Path $LB "ggml.dll"



        "ggml-base.dll"       = Join-Path $LB "ggml-base.dll"



        "ggml-cpu.dll"        = Join-Path $LB "ggml-cpu.dll"



        "ggml-cuda.dll"       = Join-Path $LB "ggml-cuda.dll"



        "cublas64_13.dll"     = "F:\CUDA\cuda-13.3\bin\cublas64_13.dll"



        "cublasLt64_13.dll"   = "F:\CUDA\cuda-13.3\bin\cublasLt64_13.dll"



    }



    $total = 0



    foreach ($k in $set.Keys) {



        $srcv = $set[$k]



        if (-not (Test-Path $srcv)) { Chk ("есть источник $k") "нет" $srcv; continue }



        $dstv = Join-Path $BINDIR $k



        if (-not (Test-Path $dstv) -or (Get-Item $srcv).LastWriteTime -ne (Get-Item $dstv).LastWriteTime) {



            Copy-Item -LiteralPath $srcv -Destination $dstv -Force



        }



        $len = (Get-Item $dstv).Length



        $total += $len



        Say ("  {0,-24} {1,12} Б" -f $k, $len)



    }



    $binFiles = @(Get-ChildItem $BINDIR -File | Where-Object { $_.Name -notlike "VERSION-*" })
    Chk "файлов в bin" $binFiles.Count 14



    Say ("  итог bin = " + $total + " Б")



    $meta = @(



        ("engine main = " + (GitS $ENGINE "rev-parse HEAD" $true)),



        ("llama master = " + (GitS $LL "rev-parse HEAD" $true)),



        ("bin файлов = " + $binFiles.Count + ", байтов = " + $total)



    )



    Set-Content -LiteralPath (Join-Path $BINDIR "VERSION-$DAY.txt") -Value $meta -Encoding utf8



    $meta | ForEach-Object { Say ("  " + $_) }



    if ($script:Fails.Count) { Say ("ИТОГ: расхождений " + $script:Fails.Count); exit 1 }



    Say "ИТОГ: Bin зелёный (живая приёмка ног - отдельный прогон)."



}







# - - - - - - - - - - - - - - - - - - - - - - - - - - - - - DISPATCH - - - - - - - - - - - - - - -



if (-not ($Preflight -or $Capture -or $Excise -or $Merge -or $Apply -or $Verify -or $Bin)) {



    Say "Нужен один режим: -Preflight | -Capture | -Excise | -Merge | -Apply | -Verify | -Bin"



    exit 2



}



$mode = @($Preflight, $Capture, $Excise, $Merge, $Apply, $Verify, $Bin)



if (@($mode | Where-Object { $_ }).Count -gt 1) { Say "Режимы взаимоисключающие."; exit 2 }



if ($Preflight) { Do-Preflight }



if ($Capture)   { Do-Capture }



if ($Excise)    { Do-Excise }



if ($Merge)     { Do-Merge }



if ($Apply)     { Do-Apply }



if ($Verify)    { Do-Verify }



if ($Bin)       { Do-Bin }



