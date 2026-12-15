<#
.SYNOPSIS
  Sign a TEST_ONLY or release MSIX locally (for test evaluation) and run Windows App Certification Kit (WACK).
.NOTES
  WACK (appcert.exe) requires an elevated Administrator PowerShell session on Windows 10/11.
  Run with: powershell -NoProfile -ExecutionPolicy Bypass -File ".\store\RUN_WACK_TEST.ps1"
#>
param(
  [string]$MsixPath = "",
  [string]$ReportPath = "dist\wack_report.xml",
  [string]$CertSubject = "",
  [switch]$SkipSign
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $MsixPath) {
  $latest = Get-ChildItem -LiteralPath (Join-Path $root 'dist') -Filter '*.msix' -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
  if (-not $latest) { throw 'dist altinda .msix paketi bulunamadi. Once MSIX_OLUSTUR.bat veya store\BUILD_MSIX.ps1 calistirin.' }
  $MsixPath = $latest.FullName
} else {
  $MsixPath = (Resolve-Path -LiteralPath $MsixPath).Path
}

$signtool = Get-Command signtool.exe -ErrorAction SilentlyContinue
if (-not $signtool) {
  $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10" -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match 'App Certification Kit|\\x64\\' } | Select-Object -First 1
}
$appcert = Get-Command appcert.exe -ErrorAction SilentlyContinue
if (-not $appcert) {
  $appcert = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10" -Recurse -Filter appcert.exe -ErrorAction SilentlyContinue |
    Select-Object -First 1
}

if (-not $appcert) { throw 'appcert.exe (Windows App Certification Kit) bulunamadi. Windows SDK / WACK kurun.' }
$appcertExe = if ($appcert -is [System.Management.Automation.CommandInfo]) { $appcert.Source } else { $appcert.FullName }

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
  Write-Host "=================================================================" -ForegroundColor Yellow
  Write-Host "WACK (appcert.exe) Yonetici (Administrator) yetkisi gerektirir." -ForegroundColor Yellow
  Write-Host "PowerShell'i 'Yonetici olarak calistir' ile acip su komutu calistirin:" -ForegroundColor Yellow
  Write-Host "  Set-Location `"$root`"" -ForegroundColor Cyan
  Write-Host "  powershell -NoProfile -ExecutionPolicy Bypass -File `".\store\RUN_WACK_TEST.ps1`" -MsixPath `"$MsixPath`"" -ForegroundColor Cyan
  Write-Host "=================================================================" -ForegroundColor Yellow
  exit 2
}

$absReport = if ([System.IO.Path]::IsPathRooted($ReportPath)) { $ReportPath } else { Join-Path $root $ReportPath }
if (Test-Path -LiteralPath $absReport) { Remove-Item -LiteralPath $absReport -Force }

$workDir = Join-Path $env:TEMP ("quantoria-wack-" + [guid]::NewGuid().ToString('N'))
$localMsix = Join-Path $workDir ([System.IO.Path]::GetFileName($MsixPath))
$localReport = Join-Path $workDir 'wack_report.xml'
New-Item -ItemType Directory -Path $workDir -Force | Out-Null

$addedTrustThumb = $null
$trustedStore = $null
try {
  Copy-Item -LiteralPath $MsixPath -Destination $localMsix -Force

  if (-not $SkipSign) {
    if (-not $signtool) { throw 'signtool.exe bulunamadi.' }
    $signExe = if ($signtool -is [System.Management.Automation.CommandInfo]) { $signtool.Source } else { $signtool.FullName }
    if (-not $CertSubject) {
      Add-Type -AssemblyName System.IO.Compression.FileSystem
      $zip = [System.IO.Compression.ZipFile]::OpenRead($localMsix)
      try {
        $entry = $zip.GetEntry('AppxManifest.xml')
        if ($entry) {
          $sr = New-Object System.IO.StreamReader($entry.Open())
          try { [xml]$mxml = $sr.ReadToEnd() } finally { $sr.Close() }
          $pubAttr = $mxml.Package.Identity.Publisher
          if ($pubAttr) { $CertSubject = $pubAttr }
        }
      } finally {
        $zip.Dispose()
      }
      if (-not $CertSubject) { $CertSubject = "CN=QuantoriaTestOnly" }
    }
    $cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
      Where-Object { $_.Subject -eq $CertSubject -and $_.NotAfter -gt (Get-Date).AddDays(1) } |
      Select-Object -First 1
    if (-not $cert) {
      $cert = New-SelfSignedCertificate -Type Custom -Subject $CertSubject -KeyUsage DigitalSignature -FriendlyName 'Quantoria Local Test Cert' -CertStoreLocation 'Cert:\CurrentUser\My' -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}')
    }
    Write-Host "MSIX imzalaniyor ($CertSubject / $($cert.Thumbprint))..."
    & $signExe sign /fd SHA256 /sha1 $cert.Thumbprint "$localMsix"
    if ($LASTEXITCODE -ne 0) { throw "signtool basarisiz oldu (kod: $LASTEXITCODE)." }

    $trustedStore = New-Object System.Security.Cryptography.X509Certificates.X509Store('TrustedPeople', 'LocalMachine')
    $trustedStore.Open('ReadWrite')
    $alreadyTrusted = $trustedStore.Certificates | Where-Object { $_.Thumbprint -eq $cert.Thumbprint } | Select-Object -First 1
    if (-not $alreadyTrusted) {
      $trustedStore.Add($cert)
      $addedTrustThumb = $cert.Thumbprint
    }
    $trustedStore.Close()
    $trustedStore = $null
  }

  Write-Host "WACK baslatiliyor: $localMsix"
  & $appcertExe reset
  & $appcertExe test -appxpackagepath "$localMsix" -reportoutputpath "$localReport"
  $wackExit = $LASTEXITCODE
  if (Test-Path -LiteralPath $localReport) {
    Copy-Item -LiteralPath $localReport -Destination $absReport -Force
    Write-Host "Rapor kaydedildi: $absReport"
  }
  Write-Host "WACK cikis kodu: $wackExit"
  exit $wackExit
}
finally {
  if ($trustedStore) { $trustedStore.Close() }
  if ($addedTrustThumb) {
    try {
      $cleanupStore = New-Object System.Security.Cryptography.X509Certificates.X509Store('TrustedPeople', 'LocalMachine')
      $cleanupStore.Open('ReadWrite')
      $toRemove = $cleanupStore.Certificates | Where-Object { $_.Thumbprint -eq $addedTrustThumb }
      foreach ($item in $toRemove) { $cleanupStore.Remove($item) }
      $cleanupStore.Close()
    } catch { }
  }
  if (Test-Path -LiteralPath $workDir) { Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue }
}
