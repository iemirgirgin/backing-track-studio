param(
    [ValidateSet("gpu", "cpu")]
    [string]$Variant = "gpu"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    if ($Variant -eq "gpu") {
        uv sync --all-groups
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        uv run pyinstaller packaging/bts.spec --noconfirm --distpath dist/gpu --workpath build/gpu
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } else {
        if (-not (Test-Path ".venv-cpu")) {
            uv venv .venv-cpu --python 3.12
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        }
        $pyCpu = ".venv-cpu\Scripts\python.exe"
        uv pip install --python $pyCpu torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cpu
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        uv pip install --python $pyCpu --no-sources . pyinstaller pillow
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & ".venv-cpu\Scripts\pyinstaller.exe" packaging/bts.spec --noconfirm --distpath dist/cpu --workpath build/cpu
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }

    $isccCandidates = @(
        (Get-Command "ISCC.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) }

    $iscc = $isccCandidates | Select-Object -First 1
    if ($iscc) {
        & $iscc "/DVariant=$($Variant.ToUpper())" "packaging\installer.iss"
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } else {
        Write-Host "ISCC.exe bulunamadi. Kurucu (.exe) olusturmak icin Inno Setup 6 kurun:"
        Write-Host "  winget install --id JRSoftware.InnoSetup -e --scope user"
    }
}
finally {
    Pop-Location
}
