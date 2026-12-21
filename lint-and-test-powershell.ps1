#!/usr/bin/env powershell
# Lint and test packages\psgallery. Self-hosted: imports the runner from this
# checkout, so it needs no install. PSGalleryWorkspace runs on both, so ci
# passes each in turn. Usage, from WSL: ./lint-and-test-powershell.ps1 [-PowerShell 7]
param([ValidateSet('5.1', '7')][string]$PowerShell = '5.1')
Import-Module (Join-Path $PSScriptRoot 'packages\psgallery\PSGalleryWorkspace') -Force
Test-PSGalleryWorkspace -Path $PSScriptRoot -PowerShell $PowerShell
