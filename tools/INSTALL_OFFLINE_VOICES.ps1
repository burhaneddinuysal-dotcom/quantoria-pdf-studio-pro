# Installs Microsoft Windows offline speech capabilities, not cloud voices.
# Requires elevation and Windows Update access during installation.
param(
    [string]$ReportPath = (Join-Path $env:TEMP 'Quantoria-Offline-Voices.json')
)
$ErrorActionPreference = 'Stop'
$report = [ordered]@{
    started = (Get-Date).ToString('o')
    state = 'running'
    languages = @()
    restartNeeded = $false
    error = ''
}
function Save-Report {
    $report | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $ReportPath -Encoding UTF8
}
Save-Report
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Windows ses paketleri için yönetici yetkisi gerekir.'
    }
    $capabilities = @(Get-WindowsCapability -Online)
    $targets = @(
        @{ language = 'Turkish'; locales = @('tr-TR') },
        @{ language = 'English'; locales = @('en-US', 'en-GB') },
        @{ language = 'German'; locales = @('de-DE') },
        @{ language = 'French'; locales = @('fr-FR') },
        @{ language = 'Spanish'; locales = @('es-ES', 'es-MX') },
        @{ language = 'Italian'; locales = @('it-IT') },
        @{ language = 'Portuguese'; locales = @('pt-PT', 'pt-BR') },
        @{ language = 'Russian'; locales = @('ru-RU') },
        @{ language = 'Arabic'; locales = @('ar-SA', 'ar-EG') },
        @{ language = 'Chinese'; locales = @('zh-CN', 'zh-TW') },
        @{ language = 'Japanese'; locales = @('ja-JP') },
        @{ language = 'Korean'; locales = @('ko-KR') },
        @{ language = 'Dutch'; locales = @('nl-NL') },
        @{ language = 'Polish'; locales = @('pl-PL') },
        @{ language = 'Swedish'; locales = @('sv-SE') },
        @{ language = 'Greek'; locales = @('el-GR') },
        @{ language = 'Hindi'; locales = @('hi-IN') },
        @{ language = 'Ukrainian'; locales = @('uk-UA') }
    )
    foreach ($target in $targets) {
        $entry = [ordered]@{
            language = $target.language
            locale = ''
            capability = ''
            state = 'unavailable'
            error = ''
        }
        $selected = $null
        # Prefer an already installed variant; otherwise use the first supported locale.
        foreach ($locale in $target.locales) {
            $candidate = $capabilities | Where-Object {
                $_.Name -like "Language.TextToSpeech~~~$locale~*"
            } | Select-Object -First 1
            if ($candidate -and (!$selected -or $candidate.State -eq 'Installed')) {
                $selected = $candidate
                $entry.locale = $locale
                if ($candidate.State -eq 'Installed') { break }
            }
        }
        if ($selected) {
            $entry.capability = $selected.Name
            if ($selected.State -eq 'Installed') {
                $entry.state = 'installed'
            } else {
                $entry.state = 'installing'
                $report.languages += $entry
                Save-Report
                try {
                    $result = Add-WindowsCapability -Online -Name $selected.Name
                    $actual = Get-WindowsCapability -Online -Name $selected.Name
                    $entry.state = if ($actual.State -eq 'Installed') { 'installed' } else { [string]$actual.State }
                    if ($result.RestartNeeded) { $report.restartNeeded = $true }
                } catch {
                    $entry.state = 'failed'
                    $entry.error = $_.Exception.Message
                }
                Save-Report
                continue
            }
        } else {
            $entry.error = 'This Windows image does not offer an offline TextToSpeech capability for these locales.'
        }
        $report.languages += $entry
        Save-Report
    }
    $notInstalled = @($report.languages | Where-Object { $_.state -ne 'installed' })
    $report.state = if ($notInstalled.Count -eq 0) { 'complete' } else { 'partial' }
} catch {
    $report.state = 'failed'
    $report.error = $_.Exception.Message
} finally {
    $report.finished = (Get-Date).ToString('o')
    Save-Report
}
