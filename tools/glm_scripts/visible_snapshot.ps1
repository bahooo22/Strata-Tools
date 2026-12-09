param([string]$Out = 'work\snapshot-0518.json')
$ErrorActionPreference = 'Continue'
$repo = 'E:\eXample\Documents\Source\Github\Qoder_i18n'
$app = Join-Path $repo 'work\stage\Qoder.exe'
$expr = @'
JSON.stringify((function(){
  const out = [];
  const seen = new Set();
  const push = (e) => {
    if (e.children.length === 0 && e.offsetParent !== null) {
      const t = (e.textContent || '').trim();
      if (t && !seen.has(t)) { seen.add(t); out.push(t.slice(0, 120)); }
    }
  };
  document.querySelectorAll('body *').forEach(push);
  for (const e of document.querySelectorAll('*')) {
    if (e.shadowRoot) e.shadowRoot.querySelectorAll('body *').forEach(push);
  }
  return out;
})())
'@
$env:ELECTRON_RUN_AS_NODE = '1'
& $app (Join-Path $repo 'tools\cdp_eval.js') 9333 workbenchScope $expr | Out-File -FilePath (Join-Path $repo $Out) -Encoding utf8
Write-Output ("saved=" + $Out + " bytes=" + (Get-Item (Join-Path $repo $Out)).Length)
