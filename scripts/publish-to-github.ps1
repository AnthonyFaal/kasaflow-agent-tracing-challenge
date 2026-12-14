param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^https://github\.com/[^/]+/[^/]+/?$')]
    [string]$RepositoryUrl
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw 'Git is not installed. Install Git for Windows and reopen PowerShell.'
}

if (-not (Test-Path '.git')) {
    git init
    if ($LASTEXITCODE -ne 0) { throw 'git init failed.' }
}

git add --all
if ($LASTEXITCODE -ne 0) { throw 'git add failed.' }

git diff --cached --quiet
if ($LASTEXITCODE -eq 1) {
    git commit -m 'Initial KasaFlow Agent Tracing Challenge submission'
    if ($LASTEXITCODE -ne 0) { throw 'git commit failed. Configure user.name and user.email first.' }
} elseif ($LASTEXITCODE -ne 0) {
    throw 'Unable to inspect the Git staging area.'
}

git branch -M main
if ($LASTEXITCODE -ne 0) { throw 'Unable to rename the branch to main.' }

$existingOrigin = git remote get-url origin 2>$null
if ($LASTEXITCODE -eq 0) {
    git remote set-url origin $RepositoryUrl
    if ($LASTEXITCODE -ne 0) { throw 'Unable to update the origin remote.' }
} else {
    git remote add origin $RepositoryUrl
    if ($LASTEXITCODE -ne 0) { throw 'Unable to add the origin remote.' }
}

git push -u origin main
if ($LASTEXITCODE -ne 0) {
    throw 'Push failed. Confirm the repository exists and authenticate with GitHub, then retry.'
}

Write-Host "Published KasaFlow to $RepositoryUrl" -ForegroundColor Green
