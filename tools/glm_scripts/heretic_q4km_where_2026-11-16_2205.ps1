# Живой носитель: где сейчас heretic Q4_K_M и что за модель лежит на D: под именем Q5_K_M.
# Зачем: префлайт шага 3 16.11 отказал на отсутствии Q4_K_M (передислокация моделей 16.11),
# а в `D:\Strata\models\llmfan46` теперь только Q5_K_M. Нужно отличить «модель удалена» от
# «модель переехала», и прочитать метаданные, чтобы не принимать Q4_K_M за Q5_K_M.
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()

Write-Host "=== 1. Поиск heretic-*Q4_K_M по всем съёмным/локальным дискам (только имена) ==="
foreach ($disk in 'C:','D:','E:','F:','G:') {
    $hits = @(Get-ChildItem -LiteralPath "$disk\" -Recurse -Depth 4 -Filter '*heretic*Q4_K_M*.gguf' -File -ErrorAction SilentlyContinue)
    Write-Host ("--- {0}: найдено {1}" -f $disk, $hits.Count)
    foreach ($h in $hits | Select-Object -First 6) {
        Write-Host ("    {0:yyyy-MM-dd HH:mm}  {1,12:N0} Б  {2}" -f $h.LastWriteTime, $h.Length, $h.FullName)
    }
}

Write-Host "`n=== 2. Свободно на D: и G: ==="
foreach ($disk in 'D:','G:','F:','E:') {
    $d = Get-PSDrive -Name $disk.TrimEnd(':') -ErrorAction SilentlyContinue
    if ($d) { Write-Host ("{0}: занято {1,7:N1} ГиБ, свободно {2,7:N1} ГиБ" -f $disk, ($d.Used/1GB), ($d.Free/1GB)) }
}

Write-Host "`n=== 3. Что за модель в llmfan46 (gguf-метаданные, только ключевые поля) ==="
foreach ($f in @(Get-ChildItem 'D:\Strata\models\llmfan46' -Filter '*.gguf' -File -ErrorAction SilentlyContinue)) {
    Write-Host ("--- " + $f.FullName + "  ({0:N0} Б)" -f $f.Length)
    $py = 'C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe'
    if (-not (Test-Path $py)) { $py = 'python' }
    $code = @'
import sys, struct
p = sys.argv[1]
def rd(f, n):
    b = f.read(n)
    assert len(b) == n, 'EOF'
    return b
def rstr(f):
    (n,) = struct.unpack('<Q', rd(f, 8)); return rd(f, n).decode('utf-8', 'replace')
def rval(f, t):
    F = {0:'<B',1:'<b',2:'<H',3:'<h',4:'<I',5:'<i',6:'<f',7:'<?',10:'<Q',11:'<q',12:'<d'}
    if t == 8:
        n, = struct.unpack('<Q', rd(f, 8)); return [rstr(f) for _ in range(n)]
    if t == 9:
        n, = struct.unpack('<Q', rd(f, 8)); et = struct.unpack('<I', rd(f, 4))[0]
        sz = {0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}[et]
        v = rd(f, sz*n); out=[]
        for i in range(n):
            out.append(struct.unpack(F[et], v[i*sz:(i+1)*sz])[0])
        return out
    k = F[t]; sz = struct.calcsize(k); return struct.unpack(k, rd(f, sz))[0]
with open(p,'rb') as f:
    assert rd(f,4) == b'GGUF', 'не GGUF'
    (ver,) = struct.unpack('<I', rd(f,4)); (nt,) = struct.unpack('<Q', rd(f,8)); (nk,) = struct.unpack('<Q', rd(f,8))
    print('  GGUF v%d, меток %d' % (ver, nk))
    want = ('general.architecture','general.name','general.quantization_version','llama.attention.head_count',
            'qwen2vocab.name','tokenizer.ggml.model','general.file_type','chat_template',
            'qwen3next.attention.layer_count','qwen35moe.block_count','qwen3next.block_count',
            'qwen35moe.attention.layer_count','tokenizer.ggml.pre','general.alignment')
    seen = {}
    for i in range(nk):
        key = rstr(f); t = struct.unpack('<I', rd(f,4))[0]; val = rval(f, t)
        if key in want or key.endswith('.layer_count') or key.endswith('head_count') or 'mtp' in key.lower() or 'draft' in key.lower():
            s = str(val)
            seen[key] = s[:120]
    for k in sorted(seen): print('   ', k, '=', seen[k])
    mtp = [k for k in seen if 'mtp' in k.lower() or 'draft' in k.lower()]
    print('   MTP/draft-меток:', len(mtp))
'@
    $tmp = 'E:\tmp\gguf_probe_2026-11-16.py'
    Set-Content -LiteralPath $tmp -Value $code -Encoding UTF8
    & $py -X utf8 $tmp $f.FullName 2>&1 | Select-Object -First 30 | ForEach-Object { Write-Host ("  " + $_) }
}
