& C:\Users\Deep\anaconda3\shell\condabin\conda-hook.ps1
conda activate base
$env:PYTHONPATH = "$PSScriptRoot\src;$PSScriptRoot\tests"
$env:PYTHONIOENCODING = "utf-8"
python @args 2>&1
