#!/bin/sh
# Local equivalent of .github/workflows/ci.yml; run it from anywhere in the repo.
set -eu
cd "$(dirname "$0")/.."
python -m unittest discover -s tests
python -m ruff check trendpilot tests
python -m ruff format --check trendpilot tests
python -m mypy trendpilot
