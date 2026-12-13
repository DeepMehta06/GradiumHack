& C:\Users\Deep\anaconda3\shell\condabin\conda-hook.ps1
conda activate base
$env:PYTHONPATH = "$PSScriptRoot\src;$PSScriptRoot\tests"
python -m unittest discover -s "$PSScriptRoot\tests" -p "test_*.py" -v 2>&1 | Select-Object -Last 60
