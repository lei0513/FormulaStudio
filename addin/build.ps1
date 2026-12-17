<#
Build the Formula Studio Word add-in (VSTO 4, AnyCPU, .NET Framework 4.7.2).

Usage:
  powershell -ExecutionPolicy Bypass -File addin\build.ps1
      Compile sources only. No manifest, no .vsto (needs a signing certificate).
  powershell -ExecutionPolicy Bypass -File addin\build.ps1 -CreateCertificate
      Create a one-off manifest signing certificate, then produce
      FormulaStudio.WordAddin.dll.manifest and FormulaStudio.WordAddin.vsto.

Why a certificate is required: the VSTO MSBuild targets
(Microsoft.VisualStudio.Tools.Office.targets) refuse to generate the manifests
unless ClickOnce manifest signing is enabled
(errCertificateMissingForManifestSigning), and signing needs a certificate
thumbprint. The self-signed certificate created here is used only for manifest
integrity: it is not a trusted publisher certificate, it does not change
SmartScreen or the Office "unknown publisher" prompt, it stays in the current
user certificate store, and it is never exported or shipped with the installer.
#>
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Configuration = 'Release',
    [switch]$CompileOnly,
    [switch]$CreateCertificate,
    [string]$CertificateSubject = 'CN=Formula Studio Add-in Build'
)

$ErrorActionPreference = 'Stop'
$projectDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$project = Join-Path $projectDirectory 'FormulaStudio.WordAddin\FormulaStudio.WordAddin.csproj'
$output = Join-Path $projectDirectory ('FormulaStudio.WordAddin\bin\' + $Configuration)

function Find-MSBuild {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (Test-Path $vswhere) {
        $found = & $vswhere -latest -products * -requires Microsoft.Component.MSBuild -find 'MSBuild\**\Bin\MSBuild.exe' |
            Select-Object -First 1
        if ($found) { return $found }
    }
    $fallback = Join-Path $env:ProgramFiles 'Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe'
    if (Test-Path $fallback) { return $fallback }
    throw 'MSBuild.exe not found. Install the "Office/SharePoint development" workload of Visual Studio 2022.'
}

function Get-ManifestCertificate([string]$subject) {
    Get-ChildItem Cert:\CurrentUser\My |
        Where-Object { $_.Subject -eq $subject -and $_.HasPrivateKey } |
        Sort-Object NotAfter -Descending |
        Select-Object -First 1
}

$msbuild = Find-MSBuild
if ($CompileOnly -and $CreateCertificate) {
    throw 'CompileOnly and CreateCertificate cannot be used together.'
}
$certificate = if (-not $CompileOnly) { Get-ManifestCertificate $CertificateSubject }
if (-not $certificate -and $CreateCertificate) {
    Write-Host "Creating manifest signing certificate: $CertificateSubject"
    $certificate = New-SelfSignedCertificate `
        -Type CodeSigningCert `
        -Subject $CertificateSubject `
        -KeyUsage DigitalSignature `
        -CertStoreLocation 'Cert:\CurrentUser\My' `
        -NotAfter (Get-Date).AddYears(5) `
        -KeyExportPolicy Exportable `
        -HashAlgorithm SHA256
}

if ($certificate) {
    Write-Host ('Manifest certificate thumbprint: ' + $certificate.Thumbprint)
    $arguments = @(
        $project, '/t:Rebuild',
        "/p:Configuration=$Configuration",
        '/p:SignManifests=true',
        "/p:ManifestCertificateThumbprint=$($certificate.Thumbprint)",
        '/v:minimal', '/nologo'
    )
}
else {
    Write-Warning 'No manifest signing certificate: compiling sources only, no .dll.manifest and no .vsto.'
    Write-Warning 'Run again with -CreateCertificate for the full VSTO output.'
    $arguments = @(
        $project, '/t:Compile',
        "/p:Configuration=$Configuration",
        '/v:minimal', '/nologo'
    )
}

& $msbuild $arguments
if ($LASTEXITCODE -ne 0) {
    throw "Build failed, MSBuild exit code $LASTEXITCODE"
}

Write-Host ''
Write-Host "Output: $output"
Get-ChildItem $output -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Extension -in '.dll', '.manifest', '.vsto' } |
    Select-Object Name, Length |
    Format-Table -AutoSize
