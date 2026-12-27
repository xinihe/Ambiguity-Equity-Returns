# Data sources and access

The analysis uses two stock-day panels: `acea_panel.csv`, containing the daily CEA index, and `minute_panel.csv`, containing daily controls, prices, and return inputs. Both panels were constructed from one-minute A-share records licensed from a commercial provider. The minute-level source data are not included in this repository.

The author’s local copy may contain the two panels under `data/local_only/` for execution. That directory is Git-ignored. The stock-day panels are not included in the public release because they are derived from licensed data and the redistribution terms have not been established.

To reproduce published results, use authorized copies of both panels and the scripts under `code/experiments/`. Database credentials must be supplied through environment variables, never in files committed to this repository.
