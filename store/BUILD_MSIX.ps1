# Build unsigned MSIX for submission to Microsoft Store, on Windows with Windows SDK.
param(
  [Parameter(Mandatory=$true)][string]$IdentityName,
  [Parameter(Mandatory=$true)][string]$Publisher,
  [string]$Version = '1.0.0.0',
  [string]$PublisherDisplayName = 'Quantoria Labs',
  [string]$DisplayName = 'Quantoria PDF Studio Pro',
  [switch]$Release,
  [switch]$Force
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$candidates = @(
  $env:QUANTORIA_PYTHON,
  $(if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'QuantoriaPDFStudio\.venv\Scripts\python.exe' }),
  $(if ($env:USERPROFILE) { Join-Path $env:USERPROFILE '.gemini\antigravity\scratch\quantoria_venv\Scripts\python.exe' }),
  (Join-Path $PWD '.venv\Scripts\python.exe')
) | Where-Object { $_ }
$python = $null
foreach ($cand in $candidates) {
  if (Test-Path -LiteralPath $cand) {
    & $cand -c "import pypdfium2, PySide6, pypdf" *> $null
    if ($LASTEXITCODE -eq 0) {
      $python = $cand
      break
    }
  }
}
if (!$python) { throw 'Saglikli proje Python ortami bulunamadi (pypdfium2/PySide6/pypdf). Once KUR_WINDOWS.bat calistirin.' }
if ($Release) {
  & $python 'release_gate.py' --root $PWD --release
  if ($LASTEXITCODE -ne 0) { throw 'Yayin kontrolleri gecilmedi. release_gate.py raporunu inceleyin.' }
} else {
  & $python 'release_gate.py' --root $PWD
  Write-Warning 'TEST PAKETI: lisans, WACK, gizlilik ve Store testleri tamamlanmadan dagitmayin.'
}
$exeDir = Join-Path $PWD 'dist\QuantoriaPDFStudio' 
$exe = Join-Path $exeDir 'QuantoriaPDFStudio.exe'
if (!(Test-Path $exe)) { throw 'EXE eksik. Önce EXE_OLUSTUR.bat çalıştırın.' }
foreach ($asset in @('StoreLogo.png', 'Square150x150Logo.png', 'Square44x44Logo.png')) {
  if (!(Test-Path (Join-Path $PWD "store\assets\$asset"))) { throw "Store paketi varlığı eksik: $asset" }
}
if ($IdentityName -notmatch '^[A-Za-z0-9][A-Za-z0-9.\-]{1,49}$') { throw 'Geçerli Partner Center Identity Name girin.' }
if ($Publisher -notmatch '^(CN|O|OU|L|S|C|ST|E)=') { throw 'Publisher, Partner Center Identity Publisher değeriyle birebir aynı olmalı.' }
if ($Version -notmatch '^\d+\.\d+\.\d+\.\d+$') { throw 'Sürüm dört parçalı olmalı: 1.0.0.0' }
$makeappx = Get-Command makeappx.exe -ErrorAction SilentlyContinue
if (!$makeappx) {
  $makeappx = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin" -Recurse -Filter makeappx.exe -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match '\\x64\\' } | Sort-Object FullName -Descending | Select-Object -First 1
}
if (!$makeappx) {
  $ackMake = Join-Path "${env:ProgramFiles(x86)}\Windows Kits\10\App Certification Kit" 'makeappx.exe'
  if (Test-Path -LiteralPath $ackMake) { $makeappx = Get-Item -LiteralPath $ackMake }
}
if (!$makeappx) { throw 'makeappx.exe bulunamadı. Windows SDK kurun.' }
$tool = if ($makeappx -is [System.Management.Automation.CommandInfo]) { $makeappx.Source } else { $makeappx.FullName }
$stage = Join-Path $env:TEMP "quantoria-msix-stage-$([guid]::NewGuid().ToString('N'))"
$tempOut = Join-Path $env:TEMP "quantoria-msix-out-$([guid]::NewGuid().ToString('N')).msix"
New-Item $stage -ItemType Directory -Force | Out-Null
try {
  Copy-Item (Join-Path $exeDir '*') $stage -Recurse -Force
  Get-ChildItem -LiteralPath $stage -Recurse -Force -Filter 'desktop.ini' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
  $docxUnpackedTpl = Join-Path $stage '_internal\docx\templates\default-docx-template'
  if (Test-Path -LiteralPath $docxUnpackedTpl) { Remove-Item -LiteralPath $docxUnpackedTpl -Recurse -Force }
  New-Item (Join-Path $stage 'Assets') -ItemType Directory | Out-Null
  Copy-Item 'store\assets\*.png' (Join-Path $stage 'Assets')
  # Values are XML-escaped to avoid malformed manifests.
  $eName = [System.Security.SecurityElement]::Escape($IdentityName)
  $ePublisher = [System.Security.SecurityElement]::Escape($Publisher)
  $ePublisherDisplay = [System.Security.SecurityElement]::Escape($PublisherDisplayName)
  $eDisplayName = [System.Security.SecurityElement]::Escape($DisplayName)
  $manifest = @"
<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10" xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10" xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities" xmlns:uap10="http://schemas.microsoft.com/appx/manifest/uap/windows10/10" IgnorableNamespaces="uap rescap uap10">
 <Identity Name="$eName" Publisher="$ePublisher" Version="$Version" ProcessorArchitecture="x64" />
 <Properties><DisplayName>$eDisplayName</DisplayName><PublisherDisplayName>$ePublisherDisplay</PublisherDisplayName><Logo>Assets\StoreLogo.png</Logo><uap10:PackageIntegrity><uap10:Content Enforcement="on" /></uap10:PackageIntegrity></Properties>
 <Resources>
  <Resource Language="tr-TR" />
  <Resource Language="en-US" />
  <Resource Language="fr-FR" />
  <Resource Language="es-ES" />
  <Resource Language="zh-CN" />
  <Resource Language="ja-JP" />
  <Resource Language="pt-PT" />
  <Resource Language="ar-SA" />
 </Resources>
 <Dependencies><TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.26100.0" /></Dependencies>
 <Applications>
  <Application Id="QuantoriaPDFStudio" Executable="QuantoriaPDFStudio.exe" EntryPoint="Windows.FullTrustApplication">
   <uap:VisualElements DisplayName="$eDisplayName" Description="PDF okuyucu ve belge araçları" BackgroundColor="transparent" Square150x150Logo="Assets\Square150x150Logo.png" Square44x44Logo="Assets\Square44x44Logo.png" />
   <Extensions>
    <uap:Extension Category="windows.fileTypeAssociation">
     <uap:FileTypeAssociation Name="pdf">
      <uap:DisplayName>PDF Document</uap:DisplayName>
      <uap:SupportedFileTypes><uap:FileType>.pdf</uap:FileType></uap:SupportedFileTypes>
     </uap:FileTypeAssociation>
    </uap:Extension>
   </Extensions>
  </Application>
 </Applications>
 <Capabilities><rescap:Capability Name="runFullTrust" /></Capabilities>
</Package>
"@
  [System.IO.File]::WriteAllText((Join-Path $stage 'AppxManifest.xml'), $manifest, [System.Text.UTF8Encoding]::new($false))
  $suffix = if ($Release) { "" } else { "_TEST_ONLY" }
  $out = Join-Path $PWD "dist\QuantoriaPDFStudio_${Version}_x64${suffix}.msix"
  if (Test-Path $out) {
    if ($Force) {
      Remove-Item -LiteralPath $out -Force
    } else {
      throw "Çıktı zaten var, üzerine yazılmadı: $out"
    }
  }
  & $tool pack /d $stage /p $tempOut /o
  if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $tempOut)) {
    throw 'MSIX paketlenemedi; Windows SDK çıktısını inceleyin.'
  }
  Move-Item -LiteralPath $tempOut -Destination $out -Force
  Write-Host "MSIX oluşturuldu: $out"
  Write-Host 'Store sertifikasyonunu, kimlik eşleşmesini ve testleri tamamlayın. Bu paket Microsoft Store için imzasızdır.'
}
finally {
  if (Test-Path -LiteralPath $tempOut) { Remove-Item -LiteralPath $tempOut -Force -ErrorAction SilentlyContinue }
  if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
}
