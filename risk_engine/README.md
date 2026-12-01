# risk_engine — P1 sensor-free disease-risk MVP

Rules engine that turns **weather (Open-Meteo, free, no key)** + the
**disease trigger matrix** + **GDD since pruning** into a daily
low / medium / high risk for each grape disease. No sensors, no training
data, stdlib-only Python (≥3.10). Implements decision D4 in
[../docs/architecture-review.md](../docs/architecture-review.md).

```
Open-Meteo hourly (T, RH, rain)
        │  weather.py   → daily features: tmin/tmax/tmean, rh_mean, rain_mm,
        │                 wet_hours (RH≥90 or rain), warm_hours (21–30 °C), hot_hours (≥35 °C)
        ▼
  gdd.py   GDD since pruning (base 10, cap 30, floor 0) → growth stage
        ▼
  rules.py evaluates data/trigger_matrix.json → level + reasons per disease
        ▼
  assess.py / __main__.py  → table or JSON (input for WhatsApp alerts later)
```

## Run

```bash
cd risk_engine
python3 -m krishimitra_risk --district nashik --pruning-date 2026-10-05
python3 -m krishimitra_risk --latlon 20.08 74.11 --pruning-date 2026-10-05 --json
python3 -m krishimitra_risk --district sangli --stage flowering   # skip GDD, force a stage
python3 -m unittest discover -s tests -v                           # offline tests
```

Districts: `nashik, niphad, sangli, tasgaon, pune, baramati` (see `data/districts.json`).

## Diseases covered (draft)

| Key | Disease | मराठी | Main trigger |
|---|---|---|---|
| `downy_mildew` | Downy Mildew | केवडा | rain ≥10 mm + 12–30 °C + long leaf wetness |
| `powdery_mildew` | Powdery Mildew | भुरी | 3 days with ≥6 h at 21–30 °C, no heat/heavy rain |
| `anthracnose` | Anthracnose | करपा | warm rain on young shoots |
| `botrytis_bunch_rot` | Botrytis Bunch Rot | घडकुज | ≥15 wet hours at 15–25 °C, flowering/ripening |
| `bacterial_leaf_spot` | Bacterial Leaf Spot | जिवाणूजन्य ठिपके | warm, humid, rainy |

## ⚠ Before farmers see this

- **All thresholds are literature-based drafts** (`validated: false` in the
  matrix). Get NRCG Pune / an agronomist to review `trigger_matrix.json`
  and flip `validated` per disease.
- **GDD stage thresholds** in `data/phenology.json` are placeholders for
  Thompson Seedless after forward pruning. Calibrate with the
  `crop_stage` answers from the weekly-observation form.
- `wet_hours` is a humidity proxy, not a leaf-wetness sensor (that comes in P5).
- The engine outputs **risk only**. Spray/dosage advice must come from a
  validated NRCG/ICAR table, never generated (architecture-review gap #4).

## Next

1. Backtest: run the engine over past seasons and compare with
   `disease_found` / `disease_name` from the weekly form responses.
2. WhatsApp alert on transition to `high` (P1).
3. Later (P4): train the random-forest predictive model on the same features and
   use these rules as its baseline.
