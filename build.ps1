param(
    [Parameter(Mandatory=$true)][string]$BoostInclude
)
$ErrorActionPreference = "Stop"
$boost = (Resolve-Path -LiteralPath $BoostInclude).Path.Replace('\','/')
if (-not (Test-Path -LiteralPath "$boost/boost/json/src.hpp")) {
    throw "Expected boost/json/src.hpp inside BoostInclude"
}
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Force -Path .build | Out-Null
    $common = @("-std=c++17", "-O2", "-DNDEBUG", "-DBOOST_ALL_NO_LIB",
        "-DBOOST_JSON_NO_LIB", "-I$boost", "-ffile-prefix-map=$boost=boost-headers")
    & g++.exe @common -c src/json.cpp -o .build/json.o
    if ($LASTEXITCODE -ne 0) { throw "Boost.JSON build failed" }
    & g++.exe @common -Wall -Wextra -static -s -municode -mconsole src/gate.cpp .build/json.o -lbcrypt "-Wl,--no-insert-timestamp" -o .build/EngGate.exe
    if ($LASTEXITCODE -ne 0) { throw "EngGate build failed" }
    Get-Item .build/EngGate.exe | Select-Object FullName, Length
} finally {
    Pop-Location
}
