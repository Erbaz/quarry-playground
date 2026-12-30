<#
.SYNOPSIS
  Sign and push a local-model playground branch for GitHub Actions evaluation.
.EXAMPLE
  .\scripts\local\submit-playground.ps1 -ModelName qwen2.5-coder-7b -Specs Q4_K_M-16k
#>
param(
    [Parameter(Mandatory = $true)][string]$ModelName,
    [Parameter(Mandatory = $true)][string]$Specs,
    [string]$SigningKey = $env:EVAL_SIGNING_KEY,
    [string]$Remote = 'origin'
)

$ErrorActionPreference = 'Stop'

if (-not $SigningKey) {
    throw 'Set EVAL_SIGNING_KEY or pass -SigningKey before submitting.'
}

$slug = "$ModelName-$Specs" -replace '\s+', '-'
$branch = "playground/$slug"

git rev-parse --verify HEAD | Out-Null
if (-not (git show-ref --verify --quiet "refs/heads/$branch")) {
    git checkout -b $branch
} else {
    git checkout $branch
}

$sha = (git rev-parse HEAD).Trim()
$hmacSha256 = [System.Security.Cryptography.HMACSHA256]::new(
    [System.Text.Encoding]::UTF8.GetBytes($SigningKey)
)
try {
    $digest = $hmacSha256.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($sha))
} finally {
    $hmacSha256.Dispose()
}
$hmac = ([System.BitConverter]::ToString($digest)).Replace('-', '').ToLowerInvariant()

$attestation = [ordered]@{
    commit_sha   = $sha
    hmac         = $hmac
    generated_at = (Get-Date).ToUniversalTime().ToString('o')
} | ConvertTo-Json -Depth 3

Set-Content -Path '.eval-attestation.json' -Value $attestation -Encoding utf8 -NoNewline
git add .eval-attestation.json
git diff --cached --quiet 2>$null
if ($LASTEXITCODE -ne 0) {
    git commit -m "Attest playground branch $branch for evaluation"
}

git push -u $Remote $branch
Write-Host "Pushed $branch (commit $sha)."
Write-Host "Actions will create eval/$slug and open a PR with the evaluation report."
