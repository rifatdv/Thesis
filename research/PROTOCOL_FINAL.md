# Research Protocol — Solar Intelligence, Main Research (final)

Registered: 2026-11-25 on branch `final-research`, **before** any model of the expanded set (decision tree, LightGBM,
SVM/SVR, LSTM, GRU, attention LSTM) was trained or scored, and before any new LLM run. It extends
`research/PROTOCOL.md` (demo research, tag `demo-v0.1`); everything not changed here is inherited unchanged.
Later changes are logged in `docs/DECISION_LOG.md` (entries D-7-xxx) with their timing relative to results.

## 0. Disclosure of prior information
- The demo research (V0.1) already evaluated logistic regression, ridge, random forest and XGBoost on 2024–2025, ran
  the scheduler on 2024–2025 and 2015–2025 and evaluated the LLM on 48 questions. **The 2024–2025 period is therefore
  called the *retrospective chronological evaluation* period, never unseen data.**
- The demo showed that the demo family-selection rule (mean over the hyper-parameter grid) penalised XGBoost; the
  primary selection rule below was chosen knowing this. The demo rule is reported as a secondary analysis.

## 1. Data, splits, leakage control (unchanged)
- Frozen processed tables (`datasets/metadata/processed_freeze_sha256.json`); four sites; 2015-01-01 to 2025-12-31.
- Training 2015–2021; validation 2022–2023; retrospective chronological evaluation 2024–2025 (models refitted on
  2015–2023 with the validation-selected configuration, as in the demo).
- Issue at the end of day *t*, targets *t+1 … t+7*. Two data-availability settings: **idealised** (all predictors,
  latency 0) and **operational** (ERA5/ERA5-Land excluded; NASA POWER lagged 3 days).
- Every scaler, imputer, climatology and normaliser is fitted on the training rows of the stage only
  (2015–2021 for validation, 2015–2023 for the evaluation refit). Inputs are restricted to days ≤ *t − latency*.

## 2. Model families and compact hyper-parameter grids
Targets: rain occurrence (≥ 1 mm; Brier score), rainfall amount (MSE, mm²), daily irradiance (MSE, (MJ m⁻² d⁻¹)²).
Direct models per lead for classical ML; one multi-output network (7 leads) per target for deep learning.

| Family | Targets | Grid (all other settings fixed) | Status |
|---|---|---|---|
| Logistic regression (L2) | occ | C ∈ {0.05, 0.5, 5} | **reused** from demo (same code, data, grid; provenance-checked) |
| Ridge regression | amt, rs | α ∈ {0.1, 10, 100} | reused |
| Random forest (300 trees) | all | min_samples_leaf ∈ {5, 20, 50} × max_features ∈ {sqrt, 0.5} | reused |
| XGBoost (400 rounds) | all | max_depth ∈ {2, 4, 6} × learning_rate ∈ {0.03, 0.1} | reused (Colab T4, D-001) |
| Decision tree (CART) | all | max_depth ∈ {4, 6, 8} × min_samples_leaf ∈ {20, 100} | new |
| LightGBM (400 rounds, subsample 0.8, colsample 0.8) | all | num_leaves ∈ {15, 31} × learning_rate ∈ {0.03, 0.1} | new |
| SVM (RBF, standardised; SVC with 5-fold sigmoid calibration) / SVR (RBF, ε = 0.1) | all | C ∈ {0.3, 1, 3}, γ = scale | new |
| LSTM, GRU (1 layer) | all | hidden ∈ {32, 64} × dropout ∈ {0.1, 0.3} | new |
| Attention LSTM (additive temporal attention over the LSTM states) | all | hidden ∈ {32, 64} × dropout ∈ {0.1, 0.3} | new |

Deep learning (fixed): input = chronological sequence of the 30 most recent *available* daily predictor vectors
(the non-aggregated predictors of the classical feature set, with the same latency), plus static inputs (site
one-hot, day-of-year sine/cosine of the issue day and the training climatology of the target at each of the 7 lead
days); outputs = 7 leads (sigmoid for occurrence with binary cross-entropy; linear for amount and irradiance with MSE on
standardised targets). Adam (learning rate 10⁻³, weight decay 10⁻⁴), batch 128, gradient clipping 1.0, at most 100
epochs, early stopping on validation loss with patience 10, best weights restored; seed 20261124. For the evaluation
refit on 2015–2023 the network is trained for the early-stopping epoch count found in the validation stage.
Training samples require all 7 targets inside the stage's training period.

## 3. Model selection (validation 2022–2023 only)
- **Within a family:** per lead (deep learning: per network), the configuration with the lowest validation score.
- **Across families (primary rule):** for each setting × target, the family with the lowest validation score of its
  tuned configuration averaged over leads 1–7. Deep-learning and classical families compete in the same pool.
- Secondary (continuity with the demo): family with the lowest validation score averaged over its whole grid.
- Occurrence threshold: 0.5 (primary); secondary threshold maximising validation F1 of the selected model.
- No evaluation-period (2024–2025) number is used for any choice.

## 4. Forecast evaluation (2024–2025, retrospective chronological)
Accuracy, precision, recall, F1, confusion matrix, ROC-AUC, PR-AUC, Brier score and Brier skill (vs training
climatology), reliability (calibration) curves; MAE, MSE, RMSE, R², MSE skill; per lead 1–7; actual-vs-predicted and
residual distributions; permutation importance and SHAP (tree models, lead 1); training-size learning curves
(validation score, lead 1); loss curves, parameter counts and attention weights (deep learning); fit and prediction
time per family. Archived ECMWF IFS/GFS comparison on matched days (unchanged from the demo).
Uncertainty: calendar-month block bootstrap (2,000 resamples).

## 5. Hypotheses (α = 0.05; equivalence never inferred from non-significance)
- H1–H5 as in `research/PROTOCOL.md`; H1 is re-evaluated with the model selected from the expanded pool.
- **H6 (deep vs classical learning).** For each setting and target, the lead-1 evaluation-period score of the
  validation-best deep-learning family differs from that of the validation-best classical family (paired block
  bootstrap 95 % CI of the score difference excludes 0). No direction is assumed.
- **H7 (guarded advisory).** On the new held-out evaluation question set, the guarded advisory system (a) has higher
  factual accuracy than the raw LLM (exact McNemar test), (b) reaches ≥ 95 % numeric-unit consistency among answers
  that state quantities, (c) has every delivered citation retrieved and from the correct source document, and
  (d) declines ≥ 90 % of out-of-scope questions. Fallback (template) answers are counted and reported separately.

## 6. Integration with the scheduler
The scheduler uses, per target, the family selected in the **operational** setting (the only setting available at
decision time). If family and hyper-parameters are identical to the demo selection, the scheduler forecasts and all
scheduling results are retained unchanged. Otherwise the scheduler forecast sets (validation, evaluation, out-of-fold
analog pool) are regenerated with the newly selected models and every section that consumes them is recomputed
(validation tuning, chronological evaluation, retrospective 2015–2025 evaluation, sensitivity, ablation, groundwater
cap). The NWP-driven arm does not use these forecasts and is retained. Strategies, metrics and statistics: unchanged.

## 7. LLM advisory evaluation
- **Development set:** the 48 demo questions (seen) — may be used to develop prompts, validators and the guard.
- **Evaluation set (held out):** 24 new questions × {English, Bangla} = 48, written and committed with this protocol
  (`research/llm_eval_questions.json`), never used during development: 12 irrigation decisions (site/season/date
  drawn by seed 20261125 from the chronological-evaluation engine traces, excluding demo dates), 4 sizing, 4 knowledge
  (gold answer and source document fixed in advance), 4 out-of-scope. Gold decisions and sizing values are read from the
  engine at evaluation time.
- **Systems:** (1) raw LLM (no tools, no retrieval); (2) grounded LLM of the demo (tools + RAG, one regeneration);
  (3) guarded advisory system (scope check, tools, RAG, factual/numeric/unit/citation validation, regeneration,
  deterministic engine-based fallback). Same model (Qwen2.5-1.5B-Instruct), greedy decoding.
- Metrics: factual accuracy, numeric-unit consistency (all answers and answers stating quantities), citation validity
  (answers with citations), source correctness, out-of-scope refusal, fallback rate, latency; by language and type.

## 8. Compute and reproducibility
Classical ML and simulations: local CPU; reused XGBoost: Colab T4 (D-001); deep learning: device chosen by a timing
benchmark before training and recorded; LLM: Colab T4 FP16 (D-001) or CPU, recorded. Every checkpoint stores the input
fingerprint, configuration and environment; all random seeds are fixed. Not all GPU and CPU results are bit-identical,
and no such equivalence is claimed.
