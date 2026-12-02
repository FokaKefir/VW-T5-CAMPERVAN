# CLAUDE.md

Python project simulating the off-grid renewable energy system of a VW T5 campervan
(PV, battery, chargers, loads). University (MSc) project.

## Conventions
- Communicate with the user in Hungarian. Code identifiers in English; docstrings/comments may be Hungarian.
- Package lives in `src/campervan_energy/` (src layout), installed editable into `.venv`.
- All model parameters live in `src/campervan_energy/params.py`; scenarios (S1–S6) in `scenarios.py`.
  Generated outputs go to `results/` (git-ignored); paper figures (PDF only) to `docs/latex/figures/`.
- Units: power in W, energy in Wh, time in s (plots in h), SOC as 0..1 internally (% in UI/plots).
- Design the model together with the user before implementing; don't add model code unprompted.

## Commands (Windows, Git Bash)
- Python: `.venv/Scripts/python`
- Install: `.venv/Scripts/python -m pip install -e ".[dev]"`
- UI: `.venv/Scripts/python -m campervan_energy.ui.app` (screenshot mode: `--screenshot <png>`)
- Tests: `.venv/Scripts/python -m pytest`
- Lint/format: `.venv/Scripts/ruff check .` / `.venv/Scripts/ruff format .`
- Figures for the paper: `.venv/Scripts/python scripts/run_simulations.py` (writes docs/latex/figures)
- Paper (MiKTeX, in docs/latex): `pdflatex main` → `bibtex main` → `pdflatex main` ×2.
  MiKTeX bin: `C:\Users\david\AppData\Local\Programs\MiKTeX\miktex\bin\x64` (may not be on PATH in old shells).
  Render pages for visual checks with PyMuPDF (installed in .venv).

## Git
- Claude makes the commits, but NEVER adds `Co-Authored-By` or any AI attribution line.
- Small, descriptive commit messages.
