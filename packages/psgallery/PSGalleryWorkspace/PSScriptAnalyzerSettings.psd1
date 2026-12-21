@{
    IncludeDefaultRules = $true
    Rules = @{
        PSUseCompatibleSyntax = @{ Enable = $true; TargetVersions = @('5.1') }
        PSPlaceOpenBrace = @{ Enable = $true }
        PSPlaceCloseBrace = @{ Enable = $true }
        PSUseConsistentIndentation = @{ Enable = $true }
        PSUseConsistentWhitespace = @{ Enable = $true }
    }
}
