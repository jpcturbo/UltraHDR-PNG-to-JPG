[CmdletBinding()]
param(
    [switch]$CreateShortcuts,
    [switch]$ForceDownload
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvDir = Join-Path $RootDir ".venv"
$ToolsDir = Join-Path $RootDir "tools"
$BuildDir = Join-Path $RootDir "_build"

Write-Host "=== UltraHDRConverter Setup ===" -ForegroundColor Cyan

# 1. Python virtual environment + PySide6
if (-not (Test-Path (Join-Path $VenvDir "Scripts\python.exe"))) {
    Write-Host "[1/4] Creating Python virtual environment..." -ForegroundColor Yellow
    python -m venv $VenvDir
}
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
Write-Host "[1/4] Installing Python dependencies..." -ForegroundColor Yellow
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $RootDir "requirements.txt")

# 2. Ensure tools\ffmpeg.exe and tools\ffprobe.exe
New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
$FfmpegOut = Join-Path $ToolsDir "ffmpeg.exe"
$FfprobeOut = Join-Path $ToolsDir "ffprobe.exe"

if ($ForceDownload -or -not (Test-Path $FfmpegOut) -or -not (Test-Path $FfprobeOut)) {
    $SysFfmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
    $SysFfprobe = Get-Command ffprobe -ErrorAction SilentlyContinue

    if (-not $ForceDownload -and $SysFfmpeg -and $SysFfprobe) {
        Write-Host "[2/4] Copying existing FFmpeg binaries into tools\..." -ForegroundColor Yellow
        Copy-Item $SysFfmpeg.Source $FfmpegOut -Force
        Copy-Item $SysFfprobe.Source $FfprobeOut -Force
    } else {
        Write-Host "[2/4] Downloading FFmpeg release build..." -ForegroundColor Yellow
        $ZipPath = Join-Path $env:TEMP "ffmpeg-release-essentials.zip"
        $ExtractDir = Join-Path $env:TEMP "ffmpeg-extract"
        Invoke-WebRequest -Uri "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile $ZipPath
        if (Test-Path $ExtractDir) { Remove-Item $ExtractDir -Recurse -Force }
        Expand-Archive -Path $ZipPath -DestinationPath $ExtractDir -Force

        $BinDir = Get-ChildItem -Path $ExtractDir -Recurse -Directory -Filter "bin" | Select-Object -First 1
        if (-not $BinDir) { throw "Could not locate 'bin' folder in downloaded FFmpeg archive." }
        Copy-Item (Join-Path $BinDir.FullName "ffmpeg.exe") $FfmpegOut -Force
        Copy-Item (Join-Path $BinDir.FullName "ffprobe.exe") $FfprobeOut -Force

        Remove-Item $ZipPath -Force -ErrorAction SilentlyContinue
        Remove-Item $ExtractDir -Recurse -Force -ErrorAction SilentlyContinue
    }
} else {
    Write-Host "[2/4] FFmpeg binaries already present in tools\." -ForegroundColor Green
}

# 3. Ensure tools\ultrahdr_app.exe
$UhdrOut = Join-Path $ToolsDir "ultrahdr_app.exe"
if ($ForceDownload -or -not (Test-Path $UhdrOut)) {
    $SysUhdr = Get-Command ultrahdr_app -ErrorAction SilentlyContinue
    if (-not $ForceDownload -and $SysUhdr) {
        Write-Host "[3/4] Copying existing ultrahdr_app.exe into tools\..." -ForegroundColor Yellow
        Copy-Item $SysUhdr.Source $UhdrOut -Force
    } else {
        $CmakeCmd = Get-Command cmake -ErrorAction SilentlyContinue
        if (-not $CmakeCmd) {
            $VsCmake = Get-ChildItem "C:\Program Files\Microsoft Visual Studio" -Recurse -Filter "cmake.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($VsCmake) { $CmakeExe = $VsCmake.FullName }
        } else {
            $CmakeExe = $CmakeCmd.Source
        }

        if (-not $CmakeExe) {
            Write-Warning "ultrahdr_app.exe not found and CMake/Visual Studio C++ tools were not detected."
            Write-Warning "Install Visual Studio C++ Build Tools or place ultrahdr_app.exe into '$ToolsDir'."
        } else {
            Write-Host "[3/4] Building ultrahdr_app.exe from google/libultrahdr..." -ForegroundColor Yellow
            if (Test-Path $BuildDir) { Remove-Item $BuildDir -Recurse -Force }
            New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null
            $SrcClone = Join-Path $BuildDir "libultrahdr"
            $OutBuild = Join-Path $BuildDir "out"

            git clone --depth 1 https://github.com/google/libultrahdr.git $SrcClone
            & $CmakeExe -S $SrcClone -B $OutBuild -DUHDR_BUILD_DEPS=1 -DUHDR_ENABLE_HEIF=0 -DUHDR_BUILD_EXAMPLES=1 -DUHDR_WRITE_XMP=ON -DUHDR_WRITE_ISO=ON
            & $CmakeExe --build $OutBuild --config Release --target ultrahdr_app -j 8

            $BuiltExe = Join-Path $OutBuild "Release\ultrahdr_app.exe"
            if (-not (Test-Path $BuiltExe)) {
                $BuiltExe = Get-ChildItem $OutBuild -Recurse -Filter "ultrahdr_app.exe" | Select-Object -First 1 -ExpandProperty FullName
            }
            if (-not $BuiltExe -or -not (Test-Path $BuiltExe)) {
                throw "Failed to locate built ultrahdr_app.exe."
            }
            Copy-Item $BuiltExe $UhdrOut -Force
            Remove-Item $BuildDir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
} else {
    Write-Host "[3/4] ultrahdr_app.exe already present in tools\." -ForegroundColor Green
}

# 4. Initialize local config.json from config.example.json if missing
$ConfigOut = Join-Path $RootDir "config.json"
$ConfigTemplate = Join-Path $RootDir "config.example.json"
if (-not (Test-Path $ConfigOut) -and (Test-Path $ConfigTemplate)) {
    Copy-Item $ConfigTemplate $ConfigOut
    Write-Host "[4/5] Created blank config.json from config.example.json." -ForegroundColor Yellow
}

# 5. Optional Desktop + Start Menu shortcuts
if ($CreateShortcuts) {
    Write-Host "[5/5] Creating Desktop and Start Menu shortcuts..." -ForegroundColor Yellow
    $Wsh = New-Object -ComObject WScript.Shell
    $TargetBat = Join-Path $RootDir "Run_UltraHDR_Converter.bat"
    $IconPath = (Join-Path $RootDir "assets\UltraHDRConverter.ico") + ",0"

    foreach ($Dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
        $Lnk = Join-Path $Dir "UltraHDRConverter.lnk"
        $Sc = $Wsh.CreateShortcut($Lnk)
        $Sc.TargetPath = $TargetBat
        $Sc.WorkingDirectory = $RootDir
        $Sc.IconLocation = $IconPath
        $Sc.WindowStyle = 7
        $Sc.Description = "Ultra HDR PNG Converter"
        $Sc.Save()
    }
} else {
    Write-Host "[4/4] Skipping shortcuts (pass -CreateShortcuts to create Desktop & Start Menu entries)." -ForegroundColor DarkGray
}

Write-Host "Setup complete! Launch via Run_UltraHDR_Converter.bat." -ForegroundColor Green
