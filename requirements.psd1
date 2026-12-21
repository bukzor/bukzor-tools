# Dev tools for lint-and-test-powershell.ps1. '[x.y.z]' is exact and
# '[x.y.z, ]' a minimum; nothing else is accepted. This repo root is an
# application, so it pins.
@{
    Pester = @{ version = '[6.3.0]'; repository = 'PSGallery' }
    PSScriptAnalyzer = @{ version = '[1.25.0]'; repository = 'PSGallery' }
}
