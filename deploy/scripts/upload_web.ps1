# Flutter 웹 앱을 빌드해서 서버에 올리기 (내 PC의 PowerShell에서 실행, 저장소 맨 위 club-it 폴더에서)
#
#   .\deploy\scripts\upload_web.ps1 -ServerIp 123.45.67.89 -KeyPath C:\keys\clubit.key
#
# 1) mobile 폴더에서 웹용으로 빌드 (서버 주소 = https://api.clubit.kr)
# 2) 서버의 ~/club-it/deploy/web 폴더 내용을 새 빌드로 교체
# Caddy가 그 폴더를 그대로 보여주므로 서버 재시작은 필요 없습니다.
param(
    [Parameter(Mandatory = $true)][string]$ServerIp,
    [Parameter(Mandatory = $true)][string]$KeyPath,
    [string]$ApiUrl = "https://api.clubit.kr",
    [string]$User = "ubuntu"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

Write-Host "1) 웹 빌드 (API: $ApiUrl)"
Push-Location (Join-Path $root "mobile")
flutter build web --release --dart-define=API_BASE_URL=$ApiUrl
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "flutter build web 실패" }
Pop-Location

Write-Host "2) 서버로 업로드"
$build = Join-Path $root "mobile\build\web"
ssh -i $KeyPath "$User@$ServerIp" "mkdir -p ~/club-it/deploy/web_new && rm -rf ~/club-it/deploy/web_new/*"
scp -i $KeyPath -r "$build\*" "${User}@${ServerIp}:~/club-it/deploy/web_new/"
# 다 올라간 뒤에 내용만 한 번에 맞춤 (폴더 자체를 바꾸면 Caddy가 보고 있던 폴더가 사라지므로 내용만 동기화)
ssh -i $KeyPath "$User@$ServerIp" "cd ~/club-it/deploy && mkdir -p web && rsync -a --delete --exclude .gitkeep web_new/ web/ && rm -rf web_new"
Write-Host "완료: 브라우저에서 https://<WEB_DOMAIN> 새로고침"
