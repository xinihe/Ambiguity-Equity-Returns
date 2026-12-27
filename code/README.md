# Code map

- `experiments/acea_build.py`: constructs the CEA panel from the licensed minute database.
- `experiments/build_panel.py`: constructs controls and return panels from the licensed minute database.
- `experiments/v4/run_v4_experiments.py`: runs the reported Fama–MacBeth, state, quintile, and input-validation analyses from `acea_panel.csv` and `minute_panel.csv`.
- `experiments/route_b_robustness.py`: checks weighted/residualised portfolio spreads and factor diagnostics.
- `experiments/route_b_tail.py`: checks tail-trimmed spreads.
- `experiments/fig_quintile.py`: plots quintile means from the summarized CSV input.

The portfolio diagnostics accept the same `--input-dir` and `--output-dir` options as the main script.

Database scripts read `DB_USER`, `DB_PASS`, `DB_HOST`, `DB_NAME`, and optional `DB_PORT` from the environment.
