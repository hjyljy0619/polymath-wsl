# AutoML Ranker Dataset Templates

## Files
- `backend/data/datasets/news_rank_train.jsonl`
- `backend/data/datasets/idea_rank_train.jsonl`

## First Load (Real Data Bootstrap)
- Source DB: `backend/vault/polymath.db`
- Loader script:
```bash
/mnt/c/polymath/venv/Scripts/python.exe /mnt/c/polymath/backend/scripts/load_automl_rank_datasets.py
```
- Current first-pass labels:
  - News: rule-based (`label_source=heuristic_v1`)
  - Idea: gate/outcome based (`label_source=gate_score|outcome_history`)

## Common Rules
- One JSON object per line (`.jsonl`)
- Must include binary target column `label` (`0` or `1`)
- UTF-8 encoding

## News Template Columns
- Required core:
  - `headline`, `what_happened`, `why_important`
  - `topic`, `category`, `region`
  - `evidence_count`, `trusted_outlet_count`
  - `impact_score`, `density_score`, `final_score`
  - `cause_confidence_score`, `impact_reliability_score`
  - `priority_story`, `source_links`
  - `label`

## Idea Template Columns
- Required core:
  - `title`, `thesis`, `asset_class`, `tickers`
  - `horizon`, `triggers`, `risks`, `sizing_hint`, `checklist`
  - `focus`, `news_count`, `lens_count`, `memory_fact_count`
  - `outcome_count`, `outcome_hit_rate`, `outcome_avg_return`, `outcome_sample_count`
  - `label`

## Retrain Command Examples
- Main env (autogluon/tpot):
```bash
/mnt/c/polymath/venv/Scripts/python.exe /mnt/c/polymath/backend/scripts/train_automl_rankers.py --task both --engine autogluon --time-limit 60
```

- Reports are archived per run in:
  - `backend/models/automl_rankers/reports/*.json`
  - `backend/models/automl_rankers/latest_report.json` keeps the latest summary

- PyCaret split env:
```bash
/mnt/c/polymath/venv_pycaret/Scripts/python.exe /mnt/c/polymath/backend/scripts/train_automl_rankers.py --task both --engine pycaret --time-limit 60
```

- Train all three engines (recommended for mid/long horizon):
```bash
/mnt/c/polymath/venv/Scripts/python.exe /mnt/c/polymath/backend/scripts/train_automl_rankers.py --task both --engine all --time-limit 120
```

## Ensemble Runtime (AutoGluon + PyCaret + TPOT)
- Ranking runtime now supports `ensemble` mode.
- Mid/long-term default weights are TPOT-heavy for idea ranking.

### Key env vars
- `POLYMATH_AUTOML_ENGINE=ensemble`
- `POLYMATH_AUTOML_IDEA_ENGINE=ensemble`
- `POLYMATH_AUTOML_ENSEMBLE_ENGINES=autogluon,pycaret,tpot`
- `POLYMATH_AUTOML_IDEA_ENSEMBLE_ENGINES=autogluon,pycaret,tpot`
- `POLYMATH_AUTOML_ENSEMBLE_WEIGHTS=autogluon:0.5,pycaret:0.2,tpot:0.3`
- `POLYMATH_AUTOML_IDEA_ENSEMBLE_WEIGHTS=autogluon:0.25,pycaret:0.2,tpot:0.55`

### Model path vars (per engine)
- News:
  - `POLYMATH_AUTOML_AUTOGLOON_MODEL_PATH`
  - `POLYMATH_AUTOML_PYCARET_MODEL_PATH`
  - `POLYMATH_AUTOML_TPOT_MODEL_PATH`
- Idea:
  - `POLYMATH_AUTOML_IDEA_AUTOGLOON_MODEL_PATH`
  - `POLYMATH_AUTOML_IDEA_PYCARET_MODEL_PATH`
  - `POLYMATH_AUTOML_IDEA_TPOT_MODEL_PATH`

- The training script now writes:
  - `backend/models/automl_rankers/latest_report.json`
  - `backend/models/automl_rankers/ensemble_manifest.json`
