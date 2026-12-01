$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$toolRoot = Join-Path $projectRoot 'build/tools'
$compilerRoot = Join-Path $toolRoot 'inno7'
$download = Join-Path $toolRoot 'innosetup-7.1.1-x64.exe'
New-Item -ItemType Directory -Force -Path $toolRoot | Out-Null
if (-not (Test-Path -LiteralPath $download)) {
    Invoke-WebRequest -Uri 'https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe' -OutFile $download
}
$signature = Get-AuthenticodeSignature -LiteralPath $download
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Pyrsys') {
    throw 'Não foi possível validar a assinatura oficial do Inno Setup.'
}
# Compiler only, in the workspace: no global development tools, shortcuts,
# file associations, uninstaller or Add/Remove Programs registration.
$compilerSetup = Start-Process -FilePath $download -ArgumentList @('/PORTABLE=1','/CURRENTUSER','/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-','/NOICONS','/TASKS=""',('/DIR="' + $compilerRoot + '"')) -WindowStyle Hidden -Wait -PassThru
if ($compilerSetup.ExitCode -ne 0) { throw "Inno Setup retornou $($compilerSetup.ExitCode)." }
Write-Output (Join-Path $compilerRoot 'ISCC.exe')
