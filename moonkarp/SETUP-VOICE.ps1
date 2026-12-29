# Optional one-time acquisition for 64-bit Windows. No speech or user files sent.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$voice=Join-Path $PSScriptRoot 'voice'; New-Item -ItemType Directory -Force $voice | Out-Null
$zip=Join-Path $voice 'whisper-bin-x64.zip'
$model=Join-Path $voice 'tiny.en-q5_1.bin'
function Get-Checked([string]$url,[string]$target,[string]$hash) {
 if (!(Test-Path $target)) { Invoke-WebRequest -Uri $url -OutFile $target }
 if ((Get-FileHash -Algorithm SHA256 $target).Hash.ToLower() -ne $hash) { throw "Digest mismatch: $target. No executable will be used." }
}
Get-Checked 'https://github.com/ggml-org/whisper.cpp/releases/download/v1.7.6/whisper-bin-x64.zip' $zip '0d2eca299c248f965bd0341bcb219db4b433c7f0c0ce2200d4df85765e8156a9'
Get-Checked 'https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-tiny.en-q5_1.bin' $model 'c77c5766f1cef09b6b7d47f21b546cbddd4157886b3b5d6d4f709e91e66c7c2b'
$dest=Join-Path $voice 'engine'
Expand-Archive -LiteralPath $zip -DestinationPath $dest -Force
$exe=Get-ChildItem $dest -Recurse -File -Filter whisper-cli.exe | Select-Object -First 1
if (!$exe) {throw 'whisper-cli.exe not found in verified package'}
$exe.FullName | Set-Content -Encoding Ascii (Join-Path $voice 'engine-path.txt')
Write-Host 'Voice engine prepared. FFmpeg and FFprobe must be on PATH. Restart START-FILEPORT.cmd.'
