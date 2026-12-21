BeforeAll {
    Import-Module "$PSScriptRoot\PSGalleryWorkspace.psd1" -Force
}

Describe 'ConvertFrom-VersionRequirement' {
    It 'reads [x.y.z] as exact' {
        InModuleScope PSGalleryWorkspace {
            $r = ConvertFrom-VersionRequirement -Name Pester -Spec '[6.3.0]'
            '{0} {1}' -f $r.Version, $r.Exact | Should -Be '6.3.0 True'
        }
    }

    It 'reads [x.y.z, ] as a minimum' {
        InModuleScope PSGalleryWorkspace {
            $r = ConvertFrom-VersionRequirement -Name Pester -Spec '[6.0.0, ]'
            '{0} {1}' -f $r.Version, $r.Exact | Should -Be '6.0.0 False'
        }
    }

    It 'rejects a bare version, naming both forms' {
        InModuleScope PSGalleryWorkspace {
            { ConvertFrom-VersionRequirement -Name Pester -Spec '6.0.0' } |
                Should -Throw "*Pester*'6.0.0'*'``[x.y.z``]'*'``[x.y.z, ``]'*"
        }
    }
}

Describe 'Find-SavedTool' {
    BeforeAll {
        foreach ($v in '1.0.0', '1.2.0') {
            New-Item -ItemType Directory "TestDrive:\tools\Tool\$v" | Out-Null
        }
        $script:tools = (Get-Item TestDrive:\tools).FullName
    }

    It 'finds the exact version saved' {
        InModuleScope PSGalleryWorkspace -Parameters @{ tools = $tools } {
            param($tools)
            $want = [pscustomobject]@{ Version = [version]'1.0.0'; Exact = $true }
            Find-SavedTool -Tools $tools -Name Tool -Requirement $want |
                Should -Be (Join-Path $tools 'Tool\1.0.0')
        }
    }

    It 'finds the newest version saved that meets a minimum' {
        InModuleScope PSGalleryWorkspace -Parameters @{ tools = $tools } {
            param($tools)
            $want = [pscustomobject]@{ Version = [version]'1.0.0'; Exact = $false }
            Find-SavedTool -Tools $tools -Name Tool -Requirement $want |
                Should -Be (Join-Path $tools 'Tool\1.2.0')
        }
    }

    It 'finds nothing when no saved version satisfies' {
        InModuleScope PSGalleryWorkspace -Parameters @{ tools = $tools } {
            param($tools)
            $want = [pscustomobject]@{ Version = [version]'1.1.0'; Exact = $true }
            Find-SavedTool -Tools $tools -Name Tool -Requirement $want | Should -BeNullOrEmpty
        }
    }
}

Describe 'Get-MembershipProblem' {
    It 'names each entry that is not a directory holding its own manifest' {
        New-Item -ItemType Directory TestDrive:\members\Good, TestDrive:\members\Bogus | Out-Null
        Set-Content TestDrive:\members\Good\Good.psd1 '@{}'
        Set-Content TestDrive:\members\Bogus\Bogus.psm1 ''
        Set-Content TestDrive:\members\stray.txt ''
        $members = (Get-Item TestDrive:\members).FullName
        InModuleScope PSGalleryWorkspace -Parameters @{ members = $members } {
            param($members)
            (Get-MembershipProblem -Packages $members | ForEach-Object { ($_ -split ':')[0] }) -join ' ' |
                Should -Be 'Bogus stray.txt'
        }
    }
}

Describe 'Get-LintTarget' {
    It 'lists PowerShell files, less those matching an exclude pattern' {
        New-Item -ItemType Directory TestDrive:\lint\M\recorders | Out-Null
        'M.psd1', 'M.psm1', 'M.Tests.ps1', 'notes.md', 'recorders\r.ps1' |
            ForEach-Object { Set-Content "TestDrive:\lint\M\$_" '' }
        $lint = (Get-Item TestDrive:\lint).FullName
        InModuleScope PSGalleryWorkspace -Parameters @{ lint = $lint } {
            param($lint)
            (Get-LintTarget -Packages $lint -Exclude '*\recorders\*' | Sort-Object Name).Name -join ' ' |
                Should -Be 'M.psd1 M.psm1 M.Tests.ps1'
        }
    }
}

Describe 'Get-LintSetting' {
    It 'checks syntax against the PowerShell the workspace declares' {
        InModuleScope PSGalleryWorkspace {
            @((Get-LintSetting -PowerShell '5.1').Rules.PSUseCompatibleSyntax.TargetVersions) +
            @((Get-LintSetting -PowerShell '7').Rules.PSUseCompatibleSyntax.TargetVersions) |
                Should -Be '5.1', '7.0'
        }
    }
}

Describe 'a workspace stub run by powershell -File' {
    BeforeAll {
        $script:repo = (Resolve-Path "$PSScriptRoot\..\..\..").ProviderPath
        $script:moduleDir = $PSScriptRoot
        $script:here = if ($PSVersionTable.PSVersion.Major -ge 7) { '7' } else { '5.1' }
        function Invoke-Stub([string]$workspace, [string]$powershell = $here) {
            $stub = Join-Path $workspace 'lint-and-test-powershell.ps1'
            Set-Content $stub (
                "Import-Module '$moduleDir' -Force`n" +
                "Test-PSGalleryWorkspace -Path `$PSScriptRoot -PowerShell $powershell")
            # Its stderr arrives as error records; under Stop the first would throw.
            $ErrorActionPreference = 'Continue'
            & (Get-Process -Id $PID).Path -NonInteractive -File $stub *> (Join-Path $workspace 'out.txt')
            $LASTEXITCODE
        }
    }

    BeforeEach {
        $script:ws = Join-Path (Get-Item TestDrive:\).FullName ([guid]::NewGuid())
        $good = Join-Path $ws 'packages\psgallery\Good'
        New-Item -ItemType Directory $good | Out-Null
        Copy-Item "$repo\requirements.psd1" $ws
        Set-Content "$good\Good.psd1" @'
@{
    RootModule = 'Good.psm1'
    ModuleVersion = '0.1.0'
    GUID = '00000000-0000-0000-0000-000000000001'
    Author = 'nobody'
    Description = 'A module with no findings and one passing test.'
    PowerShellVersion = '5.1'
    FunctionsToExport = @('Get-Good')
    CmdletsToExport = @()
    VariablesToExport = @()
    AliasesToExport = @()
}
'@
        Set-Content "$good\Good.psm1" @'
function Get-Good {
    [CmdletBinding()]
    [OutputType([string])]
    param()
    'good'
}
'@
        Set-Content "$good\Good.Tests.ps1" @'
BeforeAll {
    Import-Module "$PSScriptRoot\Good.psd1" -Force
}

Describe 'Get-Good' {
    It 'is good' {
        Get-Good | Should -Be 'good'
    }
}
'@
    }

    It 'exits 0 on a clean workspace' {
        $exit = Invoke-Stub $ws
        $exit | Should -Be 0 -Because (Get-Content -Raw "$ws\out.txt")
        Get-Content -Raw "$ws\out.txt" | Should -Match 'Tests Passed: 1,'
    }

    It 'exits 1 on a lint finding' {
        Add-Content "$ws\packages\psgallery\Good\Good.psm1" 'function Get-Bad { gci }'
        Invoke-Stub $ws | Should -Be 1
        Get-Content -Raw "$ws\out.txt" | Should -Match 'PSAvoidUsingCmdletAliases'
    }

    It 'exits 1 on a failed test' {
        (Get-Content -Raw "$ws\packages\psgallery\Good\Good.Tests.ps1") -replace "Should -Be 'good'", "Should -Be 'bad'" |
            Set-Content "$ws\packages\psgallery\Good\Good.Tests.ps1"
        Invoke-Stub $ws | Should -Be 1
        Get-Content -Raw "$ws\out.txt" | Should -Match 'Failed: 1'
    }

    It 'runs the tests on the PowerShell the workspace declares' {
        $there = if ($here -eq '7') { '5.1' } else { '7' }
        Set-Content "$ws\packages\psgallery\Good\Edition.Tests.ps1" (
            "Describe 'the runtime' { It 'is $there' { " +
            "`$PSVersionTable.PSVersion.Major -ge 7 | Should -Be `$$($there -eq '7') } }")
        $exit = Invoke-Stub $ws $there
        $exit | Should -Be 0 -Because (Get-Content -Raw "$ws\out.txt")
        Get-Content -Raw "$ws\out.txt" | Should -Match "\[\+\] is $there"
    }

    It 'exits 1 on a package directory with no manifest' {
        New-Item -ItemType Directory "$ws\packages\psgallery\Bogus" | Out-Null
        Invoke-Stub $ws | Should -Be 1
        Get-Content -Raw "$ws\out.txt" | Should -Match 'Bogus'
    }
}
