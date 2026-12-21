#!/usr/bin/env powershell
# Lint and test packages\psgallery. Self-hosted: imports the runner from this
# checkout, so it needs no install. Usage, from WSL: ./lint-and-test-powershell.ps1
Import-Module (Join-Path $PSScriptRoot 'packages\psgallery\PSGalleryWorkspace') -Force
Test-PSGalleryWorkspace -Path $PSScriptRoot
