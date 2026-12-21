@{
    RootModule = 'PSGalleryWorkspace.psm1'
    ModuleVersion = '0.1.0'
    GUID = '37c55efa-f51a-4086-bff5-bf3467ad2fb7'
    Author = 'Buck Evan'
    Description = 'Lint and test every module under a repo''s packages\psgallery, with pinned PSScriptAnalyzer and Pester.'
    PowerShellVersion = '5.1'
    CompatiblePSEditions = @('Desktop', 'Core')
    FunctionsToExport = @('Test-PSGalleryWorkspace')
    CmdletsToExport = @()
    VariablesToExport = @()
    AliasesToExport = @()
}
