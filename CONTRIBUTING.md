# Contributing to TerraWatch AI

Thanks for helping watch the forests. 🌳

## Run it locally
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
pytest -q
```

## Ground rules (non-negotiable honesty)
- Never present synthetic sample patches as real satellite imagery.
- Never claim NDVI — this engine is RGB-only (Excess Green + VARI).
- Every hectare/carbon figure must carry its assumptions.
- No invented accuracy, users, or impact numbers in docs or UI.

## Good first contributions
- Real Sentinel-2/Landsat sample pairs with verified open licences + source links
- NIR band support (true NDVI) behind an optional upload field
- Cloud-mask improvements with tests on known cloud cases
- New region presets with sourced patch areas

Open an issue first for anything large. Keep PRs focused, add tests for engine changes.
