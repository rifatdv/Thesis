# Decision and Deviation Log

Changes made after protocol registration (`research/PROTOCOL.md`, 2026-11-24). Each entry was recorded
**before** the affected experiment was run. Entries are never deleted; superseded entries are marked.

---

## D-001 — Execution hardware, numerical precision and environment (2026-11-24)

**Status:** approved by the author (2026-11-24); recorded before any forecasting model was trained and before
any LLM evaluation run. At the time of recording, no experiment output existed (`results/tables/` empty, no
`results/llm/`, no `results/forecast/`).

**Reason:** compute time. The Qwen2.5-1.5B evaluation (48 bilingual runs, up to 4 generation rounds each) is
slow on the local CPU; XGBoost training is the GPU-accelerable part of the forecasting grid.

### Original (as written in code/protocol before this entry)
| Component | Original configuration |
|---|---|
| All forecasting models (logistic, ridge, RF, XGBoost) | Local CPU (Intel, 8 logical cores), XGBoost `tree_method=hist` on CPU |
| Qwen2.5-1.5B-Instruct inference (`advisor.LocalLLM`, `e05_llm.py`) | Local CPU, **bfloat16**, greedy decoding |
| Environment | Windows 11, `F:\Solar-Intelligence\.venv`: Python 3.12.10, numpy 2.5.5, pandas 3.1.1, scikit-learn 1.9.1, xgboost 3.4.1, transformers 5.24.0, torch 2.15.0+cpu, scipy 1.18.1, matplotlib 3.11.2, pymupdf 2.1 |

### Changed configuration
| Component | New configuration |
|---|---|
| XGBoost (classification and regression; validation grid, test refits, scheduler forecast sets) | Google Colab, NVIDIA Tesla T4 (16 GB, compute capability 7.5), CUDA 13.0, `device="cuda"`, `tree_method=hist` |
| Qwen2.5-1.5B-Instruct inference | Colab T4 GPU, **float16**, greedy decoding (unchanged), same model revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, `model.safetensors` SHA-256 `dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee`, verified identical to the local copy |
| Logistic regression, ridge, random forest | Unchanged: local CPU |
| Simulation, sizing, SS-MPC scheduling, preprocessing, EDA, statistics | Unchanged: local CPU |
| Colab environment | Isolated venv `/content/si-venv` (created by `colab/setup_env.sh`): Python **3.12.3** (local 3.12.10), numpy 2.5.5, pandas 3.1.1, scikit-learn 1.9.1, xgboost 3.4.1, transformers 5.24.0 (all identical to local), **torch 2.14.1+cu130** (local 2.15.0+cpu; no CUDA 13.0 wheel of 2.15.0 exists on the PyTorch index, checked 2026-11-24). Driver 580.82.07, CUDA 13.0. Notebook kernel packages left at Colab defaults. Exact versions are written to `logs/colab_environment*.json`. |

### Consequences (stated, not assumed away)
- **The GPU/FP16 configurations are not numerically identical to the CPU/BF16 configurations.** GPU `hist`
  XGBoost uses different floating-point summation order and histogram construction from the CPU implementation;
  predictions and hence validation scores and model selection can differ slightly. FP16 and BF16 have different
  mantissa/exponent precision, and GPU kernels differ from CPU kernels, so greedy-decoded LLM text can differ token-by-token from what the CPU/BF16 setup would produce.
- No CPU-versus-GPU equivalence is claimed. All reported XGBoost and LLM results are results of the GPU
  configuration and are labelled as such in the thesis (Methodology: experimental setup; Limitations).
- Seeds (`SEED = 20261124`), hyper-parameter grids, features, data splits (train 2015–2021, validation
  2022–2023, test 2024–2025), metrics and the test set are unchanged.
- Design matrices are built with the same code and pinned library versions on both machines; this does not by
  itself guarantee bit-identical inputs across operating systems and is not claimed to.

### Implementation
- `src/solarintel/forecast.py`: XGBoost device read from environment variable `SI_XGB_DEVICE` (default `cpu`).
- `src/solarintel/advisor.py`: LLM device/dtype read from `SI_LLM_DEVICE` (default `cpu`) and `SI_LLM_DTYPE`
  (default `bfloat16`); the configuration used is stored in every LLM run record.
- Defaults reproduce the original configuration; the Colab runner sets `SI_XGB_DEVICE=cuda`,
  `SI_LLM_DEVICE=cuda`, `SI_LLM_DTYPE=float16`.

## D-002 — File transfer and checksums (2026-11-24)
Project files move between `F:\Solar-Intelligence` and Google Drive (`MyDrive/Solar-Intelligence`) through
Google Drive for Desktop. Every transferred file is verified by SHA-256 against a manifest
(`logs/transfer_manifest_*.json`). Credentials, `.env` files, API keys, the HF cache and `.venv` are never synced.

## D-2A-001 — Crop calendars from BAMIS instead of BRRI (2026-11-24, session 2a)
BRRI Rice Knowledge Bank pages contained injected spam and no variety content at retrieval; the official BAMIS crop-weather calendars (Rajshahi region, including Naogaon) were used for transplanting, heading, flowering and harvest weeks. Decided before any model training.

## D-2A-002 — Data substitutions forced by availability (2026-11-24, session 2a)
Open-Meteo's ERA5-Land archive returns null precipitation, radiation and wind, so ERA5 (0.25°) supplies rainfall timing and wind. SoilGrids 'latest' has no water-retention layers (HTTP 404), so θwp/θfc/θsat come from Saxton & Rawls (2006). SMAP (Earthdata login), BWDB (login) and BMDA (DNS failure) are unavailable, so groundwater depth is a scenario. Reference rainfall = ERA5 daily timing rescaled to CHIRPS v3 monthly totals.

## D-2A-003 — Operational forecast setting (2026-11-24, session 2a)
ERA5-Land has a 2–3-month release delay (Muñoz-Sabater et al. 2021), so it is excluded from operational predictors; NASA POWER predictors are lagged 3 days ("within several days", POWER methodology page). The idealised setting (all predictors, latency 0) is kept as an upper bound.

## D-2A-004 — Root-zone depth 0.5 m (2026-11-24, session 2a)
Zr changed from 0.3 m (assumption) to 0.5 m, the lower bound of the FAO-56 Table 22 rice rooting depth, before any simulation run. Sensitivity covers 0.3 and 0.8 m.

## D-2A-005 — Sizing criterion: 7-day-window reliability (2026-11-24, session 2a)
Made after seeing training-year (2015–2021) sizing output only; no validation or test outcome existed. The daily criterion (V_d on ≥90 % of design days) was infeasible because near-zero-PV overcast days occur regardless of array size; paddy storage (~70 mm between the refill target and the AWD threshold) buffers several days. New criterion: 7-day cumulative PV-limited capacity ≥ 7·V_d in ≥90 % of 7-day windows of design-season days.

## D-2A-006 — Land preparation excluded from the design volume (2026-11-24, session 2a)
Made after seeing training-year sizing output only. Including land preparation in V_d (saturating 0.5 m and ponding 50 mm within 7 days) gave about 18 kWp/ha, roughly 10× typical Bangladeshi practice, because it ignores staggered preparation. V_d is now the conventional crop-based peak (15-day mean of Kc·ET0+SP over η_app). The days the sized system needs to complete land preparation are reported separately. In simulation, land preparation still uses the same rule and capacity for all strategies.

## D-6B-003 — Review of D-2A-005/006 sizing changes (2026-11-24, session 6b)
Reviewed the diff of `src/solarintel/sizing.py` and the 2a rationale. Both changes were made after training-year sizing
outputs were seen, with no validation or test outcome computed; the thesis must disclose them as post-hoc design choices.
Open checks before final sizing results are used: (1) `size_system` uses bisection, which assumes reliability is
monotone in N. A full scan for the old daily criterion (Niamatpur, Aus/Aman, 12/18/25 m) was monotone, but this has not
been verified for the 7-day criterion. (2) The simulation keeps a 7-day land-preparation window, while the sized
system needs a median of 17–18 days for Boro land preparation. The resulting prep shortfall must be reported and must
be identical across strategies. (3) The 18/25 m sensitivity cases should report infeasibility explicitly, not raise.

## D-2A-007 — Land-preparation window per site-season (2026-11-24, session 2a)
Responds to the open checks in D-6B-003. Decided before any scheduling (validation or test) run existed, using training-year (2015–2021) sizing outputs only.
- Monotonicity: daily PV-limited capacity scales exactly linearly with the number of modules (pump sized to the array; doubling N doubles capacity at static heads of 9, 15, 21 and 28 m), so the bisection under the 7-day criterion is valid.
- Feasibility: all 48 sizing cases (4 sites × 3 seasons × groundwater 6/12/18/25 m) are feasible (minimum reliability 0.901); no infeasibility was suppressed.
- Land-preparation window: the simulation window is now max(7 d, training-year median days the site's governing system needs to deliver the land-preparation volume), stored in models/system_design.json. Result: Aus 7, Aman 8, Boro 11 days at all four sites. The 17–18 days quoted earlier referred to the smaller Boro-only array (11 modules); the governing array is 19 modules (Aus). Identical for all strategies. The unconstrained requirement runs keep the standard 7-day window (no circularity).

## D-2A-008 — Sizing reliability against time-varying demand (2026-11-24, session 2a)
Decided after seeing training-year sizing outputs only; no scheduling, validation or test outcome existed. The previous test compared each 7-day PV-limited capacity with 7 × the *peak* design volume on every design day, including low-demand January and early-season days. That overstated requirements, because peak demand occurs only late in the season. The test now compares each 7-day capacity with the crop's gross requirement for the same 7-day window ((Kc·ET0 + S+P)/η_app, no rainfall credit, training years), and requires this on ≥ 90 % of windows. The analytical method is unchanged. Effect at 12 m groundwater depth: governing array 16–17 modules (6.4–6.8 kWp ha⁻¹, Aus); land-preparation windows (D-2A-007) recomputed: Aus 7–9, Aman 8, Boro 13–14 days.

## D-6B-004 — Checkpoint integrity incident, data freeze and checkpoint provenance (2026-11-25)
**Incident.** On 2026-11-24 two Claude sessions ran `e02_forecast.py` cpu concurrently (14:24–14:52). Both wrote the
same lead checkpoints through one shared temporary filename, and both wrote `run_idealised_cpu.pkl` non-atomically.
During that window the processed site files were rewritten (14:28–14:32) by a repeated `e01_data.py` run.
**Evidence.** (1) Structural audit (`experiments/audit_forecast_checkpoints.py`): all 14 lead checkpoints load and are
internally consistent, and both aggregates equal the concatenation of their leads. PASS. (2) Independent recompute
on the current data of 6 of 14 checkpoints (idealised and operational leads 1, 2, 7). Lead 1 was computed before
the data rewrite. Observations, climatology, persistence, logistic and ridge outputs are bit-identical. Only
random-forest predictions differ, by at most 1.1e-14 (8.16 % of rows at idealised lead 2), and the chosen
hyper-parameters are identical. (3) Root cause, shown directly: one fitted sklearn 1.9.1 RandomForest predicting the
same input repeatedly with `n_jobs=-1` differs by up to 1.3e-15 between calls (thread-order summation of tree
outputs). With `n_jobs=1` repeated predictions are bit-identical.
**Decision.** The cpu outputs are valid and kept; nothing is recomputed. Exact comparison applies to deterministic
outputs. Parallel-RF outputs are compared with atol = 1e-10, about 10^4 times the observed noise and far below any
reported metric precision.
**Safeguards (implemented; full suite 43 tests pass).** Processed datasets frozen in
`datasets/metadata/processed_freeze_sha256.json` (raw files: `raw_sha256.json`); `e02` refuses to run if inputs
differ. Every checkpoint/aggregate stores provenance: data SHA-256 of the exact model inputs, `COMPUTE_VERSION`,
latency setting, model families, grid, seed, split, and the execution environment. Mismatched or provenance-less
checkpoints raise `StaleCheckpoint`. Writes are atomic (process-unique temp file + fsync + `os.replace`). The pre-existing
cpu outputs were "adopted" (provenance attached, payload verified bit-identical to a backup). Single-writer rule: one
Claude session only (user instruction, 2026-11-25).

## D-6B-005 — OPEN ISSUE: pump start-up power is a lookup-table artefact (2026-11-25)
Found by `experiments/e03b_pump_simulation.py` before any scheduling run and before any test outcome. In `pump.Pump`
the electrical input is rho·g·Q·H/(eta_p·eta_motor·eta_vfd), which tends to 0 as Q tends to 0. The model has no
shut-off (no-flow) power, so the "minimum operating power" is set by the first non-zero point of the 400-point
`curve()` table. Niamatpur design pump at 15 m static head: start power 2,442 / 2,294 / 1,137 / 360 W for 50 / 400 /
4,000 / 40,000 table points. Simulated 2015–2025 volume changes by +2.7 % and pumping hours by +84 % between 400 and
40,000 points. The sizing results (e03, D-2A-005..008) used 400 points. **Not changed yet.** A physical fix needs a
shut-off power assumption, and no verified source has been read for it. Decision required from the author before
e04 scheduling: (a) add a no-flow shaft-power term with a sourced shut-off power fraction, or (b) keep the model and
report the 400-point threshold as an explicit, resolution-dependent assumption with sensitivity.
Also found: the 12 m design pump cannot deliver at 25 m groundwater (static head 28 m > shut-off head 22.1 m). This is
reported as infeasible in `results/tables/e03b_min_operating_power.csv`, not raised as an error.

## D-6B-006 — SMAP and IMERG through NASA POWER: probe result (2026-11-25)
The POWER methodology page lists "High-Resolution Sources" (SMAP L4 soil moisture ~9 km from 2015-03-31; IMERG
0.1° precipitation) served through dedicated API parameters. A probe of the POWER Daily API (v2.10.5) at Porsha
(88.518 E, 24.992 N) gave: `SFMC`/`RZMC`/`PRMC` (surface / root-zone / profile soil moisture) = fill value -999
for 2015-03-29..04-05 (LST) and 2016-07-01..05 (UTC), so **SMAP remains unavailable** to this study. `IMERG_PRECTOT`
returned values with the UTC time standard only (header `sources: ['IMERG']`). IMERG is **not** added to the frozen
model inputs, because that would change the registered data design after model training. It may be used only as an
independent, labelled cross-check of the reference rainfall. Probe files are not part of `datasets/raw`.

## D-6B-007 — Resolution of D-6B-005: explicit pump start-up threshold (2026-11-25, author decision)
Decided by the author (option "explicit start threshold") before any scheduling run or test-period simulation.
`Pump.start_power_w(H_static)` = P_in at the speed step (n_max − n_min)/399 above n_min = sqrt(H_static/H0), times
`start_scale` (default 1). This reproduces the original 400-point table bit for bit (verified at 9/15/21/28 m static
head; sizing and `models/system_design.json` remain valid without re-running). The threshold no longer depends on
the interpolation resolution: Niamatpur pumping hours 2015–2025 are 22,749 at both 400 and 40,000 points, where
the old code gave 22,749 vs 41,839. The threshold is an **assumption without a physical source** (the model has no
no-flow shaft power). Its consequence that start-up power at 21 m is below that at 15 m is a property of this
assumption, not a measured behaviour. Sensitivity: `start_scale` ∈ {0.5, 1.5} in the scheduling sensitivity analysis.
Regression test: `tests/test_physics.py::test_pump_start_threshold_resolution_independent_and_scalable`.

## D-6B-008 — Scheduling experiment made resumable; pump start-up sensitivity added (2026-11-25)
Before the first scheduling run. `e04_scheduling.py` writes `results/scheduling/provenance.json` (SHA-256 of
the frozen-data manifest, scheduler forecast set, system design and the simulation source files). It refuses to mix
outputs if these change. Each section (validation tuning, frozen test, NWP arm, all-years, each sensitivity scenario,
ablation) is written atomically and reloaded on resume, so no section is run twice. Two sensitivity scenarios were
added for D-6B-007: pump start-up threshold x0.5 and x1.5. No strategy, metric, tuning grid or selection rule was
changed.

## D-6B-009 — Correction to D-6B-004: aggregate-vs-lead comparison was not exact (2026-11-25)
D-6B-004 stated that both cpu aggregates "equal the concatenation of their leads". That audit used
`assert_frame_equal` with its default relative tolerance (1e-5), not an exact comparison. Re-audited with an
explicit policy (`experiments/audit_forecast_checkpoints.py`): keys, observations, logistic/ridge/climatology/
persistence predictions and non-RF validation scores must be **exact**; random-forest predictions may differ by
atol 1e-10 and RF validation scores by rtol 1e-12. Result: `run_idealised_cpu.pkl` is bit-identical to its leads.
`run_operational_cpu.pkl` differs from its leads only in RF predictions (max 1.42e-14; the leads and the aggregate
were written by the two concurrent processes) and in 3 RF validation scores (relative 2.6e-16). The selected
hyper-parameters are identical. The same differences exist in the pre-adoption backup, so no file changed. The
model selection (`models/forecast_selection.json`) and all reported metrics are unaffected at any reported precision.

## D-6B-010 — Scheduling sections run in parallel processes (2026-11-25)
Execution only; no change to any computation. The sequential run would take about 18 h on one core (validation and
test alone took 938 s). After validation, test and NWP sections were complete, the sequential process was stopped
and the remaining sections were run as 8 single-threaded processes (`SI_E04_PART` = allyears | ablation |
sens:i/6). This is order-independent: `run_set` creates a fresh, seeded `AnalogPool` for every site-season-year case,
and the strategy order within a case is unchanged. Each process writes only its own section files, atomically.

## D-6B-011 — Documentation correction: advisor fallback (2026-11-25)
The `advisor.py` docstring and the Chapter 4 draft stated that an answer still invalid after one regeneration is
replaced by "a labelled template answer". The code (`run_advisor`) never did this: it returns the regenerated
answer and records the validator result. The docstring and the thesis now describe the implemented behaviour. No
code or result changed; the LLM evaluation (H5) measured the implemented behaviour.

## D-6B-012 — Bug fix: rainfall-aware strategy in the NWP-driven arm never irrigated (2026-11-25)
Found while verifying results for Chapter 5. The NWP-driven test arm passed the strategy names "SS-MPC (NWP)" and
"RAIN-AWARE (NWP)" to `run_case`. `run_case` normalises names starting with "SS-MPC", but the baseline rules
(`sim.rule_decision`) dispatch on the exact names "AWD"/"RAIN-AWARE". So "RAIN-AWARE (NWP)" never triggered a
field refill. Its reported results were invalid: Boro 1,960 m³, 313 mm unmet demand, 94 violation days. In isolation
the same rule with the same ECMWF table gives 10,145 m³ with no unmet demand (Porsha, Boro 2025). Fix (experiment
script only; simulation code unchanged, so the provenance of all other sections is unaffected): the NWP arm passes
plain names and adds the " (NWP)" label afterwards, and `run_set` now rejects strategy names that the rules do not
recognise. Only the NWP section was recomputed. The SS-MPC (NWP) rows are identical to the previous run (24/24), the
groundwater-cap rows are identical, and every other section was reloaded from cache. The invalid file is kept at
`results/scheduling/_invalid/test_nwp_runs_D-6B-012_invalid.csv`. No other section used suffixed names (validation and
ablation use "SS-MPC#…", which the rules handle; sensitivity and cap use plain names).

## D-6B-013 — Independent review corrections (2026-11-25)
After all experiments, an independent review raised 24 findings. Corrections were applied to the text and tables only;
no experiment was re-run and no hypothesis or registered criterion was changed. Supplementary analyses were computed
from existing outputs and reported in addition to the registered ones: (a) a one-sided upper bound of the mean
unmet-demand difference for H3 non-inferiority, because the registered median-based interval is degenerate when most
differences are zero (`e06_h3_noninferiority_mean.csv`); (b) LLM metrics restricted to answers that contain quantities
or citations, because the registered metrics count answers without them as correct (only 1 of 48 answers cited a
document). The 80 % groundwater cap was found to be derived from the test seasons themselves and is now reported as
retrospective. Chapter 1's description of Acharjee et al. (2017) and the attribution of ERA5-Land's latency to
Muñoz-Sabater et al. (2021) were corrected after re-checking the sources. Details: `thesis/review/`.

## D-7-001 — Main research protocol registered (2026-11-25)
- **Decision:** `research/PROTOCOL_FINAL.md` and the held-out LLM evaluation set `research/llm_eval_questions.json`
  registered on branch `final-research` before any expanded-set model was trained or scored and before any new LLM run.
- **Disclosure:** 2024–2025 were evaluated in the demo (tag `demo-v0.1`) and are called the retrospective chronological
  evaluation period. The primary family-selection rule (tuned configuration, mean over leads) was chosen after the demo
  had shown that the demo rule (grid mean) penalised XGBoost; the demo rule is reported as a secondary analysis.
- **Reuse:** logistic/ridge/random-forest/XGBoost validation grids and evaluation predictions are reused (same code,
  frozen data and grids; provenance-checked), not re-run.
