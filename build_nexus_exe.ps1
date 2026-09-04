# build_nexus_exe.ps1
# Compile NexusAgents.exe — l'application Windows native « Nexus Agents —
# Console de test » (WinForms, aucun navigateur, aucune dépendance externe).
#
# Source : NexusAgentsApp.cs (à la racine). Compilation avec le csc.exe du
# .NET Framework présent sur Windows. Un icône NexusAgents.ico est générée
# et embarquée (/win32icon). L'état de la simulation est persisté dans
# %APPDATA%\NexusAgents\state.xml.
#
# Usage :  powershell -ExecutionPolicy Bypass -File build_nexus_exe.ps1
# Vérif. headless :  NexusAgents.exe --selftest   (rapport dans %TEMP%)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$src = Join-Path $root "NexusAgentsApp.cs"
if (-not (Test-Path $src)) { throw "NexusAgentsApp.cs introuvable à la racine." }

# Compilateur C# du .NET Framework (présent sur toutes les versions de Windows)
$cscCandidates = @(
    "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    "C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe"
)
$csc = $cscCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $csc) { throw "csc.exe introuvable (.NET Framework absent ?)." }

# ---- 1. Icône générée (32x32, arrondie, dégradé indigo -> violet, « N ») ----
Add-Type -AssemblyName System.Drawing
$icoPath = Join-Path $root "NexusAgents.ico"
$bmp = New-Object System.Drawing.Bitmap 32,32
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$rect = New-Object System.Drawing.Rectangle 0,0,32,32
$path = New-Object System.Drawing.Drawing2D.GraphicsPath
$r = 8
$path.AddArc(0,0,16,16,180,90)
$path.AddArc(16,0,16,16,270,90)
$path.AddArc(16,16,16,16,0,90)
$path.AddArc(0,16,16,16,90,90)
$path.CloseFigure()
$brush = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
    $rect,
    [System.Drawing.Color]::FromArgb(124,136,240),
    [System.Drawing.Color]::FromArgb(94,84,224),
    45)
$g.FillPath($brush, $path)
$font = New-Object System.Drawing.Font("Segoe UI", 16, [System.Drawing.FontStyle]::Bold)
$sf = New-Object System.Drawing.StringFormat
$sf.Alignment = [System.Drawing.StringAlignment]::Center
$sf.LineAlignment = [System.Drawing.StringAlignment]::Center
$g.DrawString("N", $font, [System.Drawing.Brushes]::White, (New-Object System.Drawing.RectangleF 0,-1,32,32), $sf)
$hicon = $bmp.GetHicon()
$icon = [System.Drawing.Icon]::FromHandle($hicon)
$fs = [System.IO.File]::Create($icoPath)
$icon.Save($fs)
$fs.Close()
$g.Dispose(); $bmp.Dispose(); $path.Dispose(); $brush.Dispose(); $font.Dispose(); $sf.Dispose()
Write-Host "Icône générée : $icoPath"

# ---- 2. Source C# dans %TEMP% (chemins sans espaces, UTF-8 avec BOM) ----
$srcTmp = Join-Path $env:TEMP "NexusAgentsApp.cs"
$content = [System.IO.File]::ReadAllText($src, [System.Text.Encoding]::UTF8)
[System.IO.File]::WriteAllText($srcTmp, $content, (New-Object System.Text.UTF8Encoding($true)))
$icoTmp = Join-Path $env:TEMP "NexusAgents.ico"
Copy-Item $icoPath $icoTmp -Force

# Manifest : DPI aware (rendu net sur écrans haute densité)
$manifestTmp = Join-Path $env:TEMP "NexusAgents.manifest"
$manifest = @'
<?xml version="1.0" encoding="utf-8"?>
<assembly manifestVersion="1.0" xmlns="urn:schemas-microsoft-com:asm.v1">
  <application xmlns="urn:schemas-microsoft-com:asm.v3">
    <windowsSettings>
      <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true</dpiAware>
    </windowsSettings>
  </application>
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">
    <security>
      <requestedPrivileges>
        <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
      </requestedPrivileges>
    </security>
  </trustInfo>
  <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1">
    <application>
      <supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/>
    </application>
  </compatibility>
</assembly>
'@
[System.IO.File]::WriteAllText($manifestTmp, $manifest, (New-Object System.Text.UTF8Encoding($true)))

# ---- 3. Compilation ----
$outTmp = Join-Path $env:TEMP "NexusAgents.exe"
if (Test-Path $outTmp) { Remove-Item $outTmp -Force }

$cscArgs = @(
    "/nologo",
    "/target:winexe",
    "/out:$outTmp",
    "/win32icon:$icoTmp",
    "/win32manifest:$manifestTmp",
    "/r:System.dll",
    "/r:System.Drawing.dll",
    "/r:System.Windows.Forms.dll",
    "/r:System.Xml.dll",
    $srcTmp
)
& $csc @cscArgs

if ($LASTEXITCODE -ne 0) { throw "Échec de la compilation csc (code $LASTEXITCODE)." }

$out = Join-Path $root "NexusAgents.exe"
Copy-Item $outTmp $out -Force

$info = [System.Reflection.AssemblyName]::GetAssemblyName($out)
Write-Host ("OK : {0} ({1:N0} octets, version {2})" -f $out, (Get-Item $out).Length, $info.Version)