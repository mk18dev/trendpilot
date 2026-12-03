# Local equivalent of .github/workflows/ci.yml; run it from anywhere in the repo.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
python -m unittest discover -s tests
python -m ruff check trendpilot tests
python -m ruff format --check trendpilot tests
python -m mypy trendpilot
