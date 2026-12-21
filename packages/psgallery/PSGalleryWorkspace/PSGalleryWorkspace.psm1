Set-StrictMode -Version Latest

function ConvertFrom-VersionRequirement {
    # One requirements.psd1 version: '[x.y.z]' is exact, '[x.y.z, ]' a minimum.
    # PSResourceGet reads a bare 'x.y.z' as exact too, but it reads as a
    # minimum to anyone used to pyproject.toml, so it is refused.
    [CmdletBinding()]
    [OutputType([pscustomobject])]
    param([string]$Name, [string]$Spec)
    if ($Spec -match '^\[\s*(\d+(\.\d+){1,3})\s*\]$') {
        return [pscustomobject]@{ Version = [version]$Matches[1]; Exact = $true }
    }
    if ($Spec -match '^\[\s*(\d+(\.\d+){1,3})\s*,\s*\]$') {
        return [pscustomobject]@{ Version = [version]$Matches[1]; Exact = $false }
    }
    throw "requirements.psd1: $Name version '$Spec' is neither '[x.y.z]' (exact) nor '[x.y.z, ]' (minimum)"
}

function Find-SavedTool {
    # The directory of the newest saved version of $Name that satisfies
    # $Requirement, or nothing. Save-PSResource lays tools out as
    # <Tools>\<Name>\<Version>\.
    [CmdletBinding()]
    [OutputType([string])]
    param([string]$Tools, [string]$Name, [pscustomobject]$Requirement)
    $saved = Join-Path $Tools $Name
    if (-not (Test-Path $saved)) {
        return
    }
    $versions = foreach ($dir in Get-ChildItem $saved -Directory) {
        $v = $null
        if ([version]::TryParse($dir.Name, [ref]$v)) {
            $v
        }
    }
    $fits = @($versions | Where-Object {
            if ($Requirement.Exact) { $_ -eq $Requirement.Version } else { $_ -ge $Requirement.Version }
        } | Sort-Object -Descending)
    if ($fits.Count -gt 0) {
        Join-Path $saved $fits[0].ToString()
    }
}

function Get-MembershipProblem {
    # Every entry in $Packages must be a directory <Name> holding <Name>.psd1,
    # as a uv workspace rejects a member with no pyproject.toml.
    [CmdletBinding()]
    [OutputType([string])]
    param([string]$Packages)
    foreach ($entry in Get-ChildItem $Packages -Force) {
        if (-not $entry.PSIsContainer) {
            "$($entry.Name): not a package directory"
        }
        elseif (-not (Test-Path (Join-Path $entry.FullName "$($entry.Name).psd1"))) {
            "$($entry.Name): no module manifest $($entry.Name).psd1"
        }
    }
}

function Get-LintTarget {
    [CmdletBinding()]
    [OutputType([System.IO.FileInfo])]
    param([string]$Packages, [string[]]$Exclude = @())
    Get-ChildItem $Packages -Recurse -File -Include *.ps1, *.psm1, *.psd1 |
        Where-Object {
            $path = $_.FullName
            -not ($Exclude | Where-Object { $path -like $_ })
        }
}

function Get-LintSetting {
    # PSScriptAnalyzer settings for a workspace with no
    # PSScriptAnalyzerSettings.psd1 of its own.
    [CmdletBinding()]
    [OutputType([hashtable])]
    param([string]$PowerShell)
    $target = if ($PowerShell -eq '7') { '7.0' } else { '5.1' }
    @{
        IncludeDefaultRules = $true
        Rules = @{
            PSUseCompatibleSyntax = @{ Enable = $true; TargetVersions = @($target) }
            PSPlaceOpenBrace = @{ Enable = $true }
            PSPlaceCloseBrace = @{ Enable = $true }
            PSUseConsistentIndentation = @{ Enable = $true }
            PSUseConsistentWhitespace = @{ Enable = $true }
        }
    }
}

function Import-Tool {
    # Import the saved version of a dev tool that meets its requirement,
    # saving one first if none does. Saving needs PowerShell 7 (pwsh.exe),
    # which carries PSResourceGet, whichever PowerShell runs the tests.
    [CmdletBinding()]
    param([string]$Tools, [string]$Name, [hashtable]$Spec)
    $want = ConvertFrom-VersionRequirement -Name $Name -Spec $Spec.version
    $dir = Find-SavedTool -Tools $Tools -Name $Name -Requirement $want
    if (-not $dir) {
        $range = if ($want.Exact) { "[$($want.Version)]" } else { "[$($want.Version), ]" }
        $save = "`$ErrorActionPreference = 'Stop'; Save-PSResource -Name $Name -Version '$range'" +
        " -Repository $($Spec.repository) -TrustRepository -Path '$Tools';" +
        " Get-ChildItem -Recurse '$Tools\$Name' | Unblock-File"
        pwsh.exe -NoProfile -NonInteractive -Command $save
        if ($LASTEXITCODE -ne 0) {
            throw "could not save $Name $range to $Tools (needs pwsh.exe: winget install --id Microsoft.PowerShell)"
        }
        $dir = Find-SavedTool -Tools $Tools -Name $Name -Requirement $want
    }
    Import-Module (Join-Path $dir "$Name.psd1") -Global -Force
}

function Test-PSGalleryWorkspace {
    <#
    .SYNOPSIS
    Lint and test every module under <Path>\packages\psgallery, on the PowerShell it targets.

    .DESCRIPTION
    Reads the dev tools (Pester, PSScriptAnalyzer) and their versions from
    <Path>\requirements.psd1, saving any that are missing to
    %LOCALAPPDATA%\PSGalleryWorkspace\tools\<Name>\<Version>, shared by every
    repo. No module path on the machine changes. Then checks that each entry
    of packages\psgallery is a directory <Name> holding <Name>.psd1, runs
    PSScriptAnalyzer (with <Path>\PSScriptAnalyzerSettings.psd1 if present,
    else this module's defaults), and runs Pester.

    Prints every finding and the Pester report, then throws if any check
    failed, so `powershell -File` on a calling script exits 1.

    .PARAMETER Path
    The repo root. Defaults to the current location.

    .PARAMETER PowerShell
    The PowerShell the workspace's code targets: '7' (pwsh.exe, the
    default) or '5.1' (Windows PowerShell, powershell.exe). Tests run there,
    relaunching this command in it when the current session is the other
    one, and lint checks syntax against it.

    .PARAMETER LintExclude
    Wildcard patterns on full paths of files not to lint.
    #>
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Position = 0)]
        [string]$Path = (Get-Location).ProviderPath,
        [ValidateSet('5.1', '7')]
        [string]$PowerShell = '7',
        [string[]]$LintExclude = @()
    )
    $ErrorActionPreference = 'Stop'

    $here = if ($PSVersionTable.PSVersion.Major -ge 7) { '7' } else { '5.1' }
    if ($here -ne $PowerShell) {
        $exe = if ($PowerShell -eq '7') { 'pwsh.exe' } else { 'powershell.exe' }
        # PowerShell 7 ignores the Windows zone map: it puts any UNC host with
        # a dot in the Internet zone, where RemoteSigned refuses an unsigned
        # script. \\wsl$\ names the same share with no dot.
        $share = { param($p) ($p -replace '^\\\\wsl\.localhost\\', '\\wsl$$\') -replace "'", "''" }
        $quoted = ($LintExclude | ForEach-Object { "'{0}'" -f ($_ -replace "'", "''") }) -join ','
        $call = "Import-Module '{0}' -Force; Test-PSGalleryWorkspace -Path '{1}' -PowerShell {2}" -f
        (& $share $PSScriptRoot), (& $share $Path), $PowerShell
        if ($quoted) {
            $call += " -LintExclude $quoted"
        }
        & $exe -NoProfile -NonInteractive -Command $call
        if ($LASTEXITCODE -ne 0) {
            throw "lint and test failed under $exe"
        }
        return
    }

    $required = Import-PowerShellDataFile (Join-Path $Path 'requirements.psd1')
    $tools = Join-Path $env:LOCALAPPDATA 'PSGalleryWorkspace\tools'
    New-Item -ItemType Directory -Force $tools | Out-Null
    foreach ($name in $required.Keys) {
        Import-Tool -Tools $tools -Name $name -Spec $required[$name]
    }

    $packages = Join-Path $Path 'packages\psgallery'
    $problems = @(Get-MembershipProblem -Packages $packages)
    $problems | Out-String

    $settings = Join-Path $Path 'PSScriptAnalyzerSettings.psd1'
    if (-not (Test-Path $settings)) {
        $settings = Get-LintSetting -PowerShell $PowerShell
    }
    $findings = @(Get-LintTarget -Packages $packages -Exclude $LintExclude |
            ForEach-Object { Invoke-ScriptAnalyzer -Path $_.FullName -Settings $settings })
    $findings | Format-Table -AutoSize ScriptName, Line, Severity, RuleName, Message | Out-String -Width 200

    $config = New-PesterConfiguration
    $config.Run.Path = $packages
    # Pester derives the default from the current location, which under
    # \\wsl.localhost is provider-qualified ("...FileSystem::\\...") and fails.
    $config.Run.RepoRoot = $Path
    $config.Run.PassThru = $true
    $config.Output.Verbosity = 'Detailed'
    $result = Invoke-Pester -Configuration $config

    if ($problems.Count -gt 0 -or $findings.Count -gt 0 -or $result.Result -ne 'Passed') {
        throw ("{0} membership problem(s), {1} lint finding(s), tests {2}" -f
            $problems.Count, $findings.Count, $result.Result)
    }
}

Export-ModuleMember -Function Test-PSGalleryWorkspace
