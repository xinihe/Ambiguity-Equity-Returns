# Ambiguity and Equity Returns: Replication Package

This repository contains the code and manuscript files for the v7 revision of *Ambiguity and Equity Returns: Evidence from Intraday Distribution Dynamics in China’s A-Share Market*.

## Data access

The minute-level source data and stock-day analysis panels are proprietary/licensed and are not included in this public repository. Machine-readable result files derived from these data are also excluded. They may be requested from the corresponding author and shared only to the extent permitted by the source-data licence.

## Repository layout

- `code/experiments/acea_build.py` builds the CEA index panel from the licensed minute database.
- `code/experiments/build_panel.py` builds the daily controls and return panel from that database.
- `code/experiments/v4/run_v4_experiments.py` reproduces the reported date-level regressions, state contrasts, quintile spreads, and validation summary from the two panel CSVs.
- `code/experiments/route_b_robustness.py` and `route_b_tail.py` provide additional portfolio and tail diagnostics.
- `manuscript/` contains the v7 LaTeX source, compiled PDF, bibliography, and figures.
- `docs/` contains the experiment design/results notes and review correspondence.
- `data/local_only/` and `outputs/local_only/` are local-only and Git-ignored.

## Reproduce the main estimates

Use Python 3.9 or later and install dependencies from `requirements.txt`. With licensed local panel files present, run from the repository root:

```bash
python code/experiments/v4/run_v4_experiments.py \
  --input-dir data/local_only \
  --output-dir outputs/local_only/recomputed_v4
```

The resulting outputs are written under the ignored `outputs/local_only/` directory. The additional portfolio diagnostics can be run with `python code/experiments/route_b_robustness.py --input-dir data/local_only --output-dir outputs/local_only` and `python code/experiments/route_b_tail.py --input-dir data/local_only --output-dir outputs/local_only`. To rebuild panels from the licensed database, set `DB_USER`, `DB_PASS`, `DB_HOST`, and `DB_NAME` as environment variables (optional `DB_PORT`) and use the scripts under `code/experiments/`. Never commit database credentials.

## Data Availability

The replication scripts, manuscript source, and documentation are publicly available in this repository. The minute-level source data and stock-day analysis panels are proprietary/licensed and are not included. Machine-readable result files derived from these data are also not included; they may be requested from the corresponding author and shared only to the extent permitted by the source-data licence.

## Reuse

No open-source licence is included. Public visibility of this repository does not grant rights to reuse the manuscript, data, or code.
