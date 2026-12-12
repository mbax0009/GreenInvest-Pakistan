# Engineering history

> Historical audit and migration records consolidated during the GitHub repository cleanup. Some legacy screenshot references were intentionally removed from the active documentation set.


---

## Source: `AUDIT.md`

# GreenInvest Pakistan — Product and Engineering Audit

Audit date: 2026-07-17
Scope: every source file, configuration file, documentation file, input dataset, and generated CSV currently present in the repository (excluding the local virtual environment and Python cache files).
Current model: annual screening model
Current application: Streamlit single-file app, 2,393 lines

## Executive conclusion

GreenInvest currently produces internally coherent annual screening calculations for many ordinary inputs, but the product overstates what those calculations can support. The largest risks are not visual. They are:

1. Annual energy totals are used as if energy were available at the same time. This materially weakens battery, export-reduction, and backup conclusions.
2. Ten Streamlit tabs execute eagerly. A normal rerun calculates comparisons, 300 uncertainty cases, sensitivity cases, and all charts even when the user is editing one input.
3. Recommendations are assembled from several separate score, verdict, grade, and warning systems. Their rules overlap and can contradict one another.
4. The scenario identifier omits financially important assumptions and collides across distinct plans.
5. The generated-data pipeline has no schema, tariff, source-data, cost-data, or model version.
6. Tariff and cost defaults have no effective date or authoritative source record.
7. The app claims support for homes, schools, and businesses, but the calculator hard-codes `customer_type="Residential"`.
8. Battery backup suitability is mentioned without checking both inverter power (kW) and usable energy (kWh).
9. A composite suitability score uses unvalidated absolute thresholds and rewards project scale and carbon output.
10. The repository has no automated test suite.

The correct first product target is a credible **screening decision tool**, not an engineering design tool. Quick results must be described as approximate until an hourly load and generation model is selected and run.

## Repository inventory

### Application and model

| File | Observed role | Main findings |
|---|---|---|
| `app.py` | Streamlit UI, state, calculations, recommendations, simulations, charts, tables | 2,393 lines; ten eager tabs; about 4.9 seconds for a default AppTest rerun; UI duplicates financial and energy outputs; advanced analysis always runs |
| `calculator.py` | Annual solar, battery, finance, scoring, and recommendation model | 1,320 lines; 16 duplicated result fields; duplicate `get_system_size_label`; IRR calculated twice; annual battery dispatch; weak validation; non-unique scenario ID |
| `analysis.py` | Additional deterministic analyses | Has a guarded `main`, but writes during analysis and depends on unversioned generated CSV |
| `generate_scenarios.py` | National deterministic scenario generator | Executes on import; holds all projects, results, and cashflows in memory; duplicates cost dictionaries; no CLI or metadata |
| `quality_check.py` | Ad hoc data checks and summaries | Executes on import; checks the opaque score rather than physical/financial invariants |
| `battery_analysis.py` | Battery comparison export | Executes on import; applies a hard seven-year battery threshold |
| `battery_break_even_cost.py` | Battery break-even and price grid | Executes on import; creates an 809,248-row CSV in memory; no schema/model metadata |
| `break_even_tariff_analysis.py` | Tariff break-even analysis | Executes on import; silently substitutes tariff and discount defaults when columns are absent |
| `optimization_analysis.py` | Objective selection and composite scorecard | Executes on import; filters/ranks using the opaque viability score; introduces another unvalidated composite score |
| `monte_carlo_simulation.py` | Portfolio simulation | Executes on import; silently adds missing assumptions; independent undocumented triangular distributions; calls frequency “probability”; no failed-run summary or confidence interval |
| `sensitivity_analysis.py` | Portfolio sensitivity analysis | Executes on import; invalid `LOW/MED/HIGH/MAX` labels; catches failures into rows; no schema migration contract |

### Configuration, documentation, and input data

| File | Finding |
|---|---|
| `.streamlit/config.toml` | Explicit accessible light theme exists; this is useful but does not address model credibility |
| `requirements.txt` | Declares only Streamlit, Plotly, and pandas; NumPy, pytest, Ruff, and a type checker are absent; versions are broad ranges |
| `README.txt` | Empty |
| `docs/methodology.md` | Short, outdated, and still describes the composite score and “policy exposure”; no formulas, dates, versions, or detailed limitations |
| `data/city_pvout.csv` | 121 unique cities; PVOUT 1,435–1,891 kWh/kW/year; 55 direct site values and 66 interpolated estimates; no source URL, retrieval date, or dataset version |
| `data/default_costs.csv` | 11 sizes; all confidence `C`; no source date or version; values are redefined elsewhere |
| `data/assumptions.csv` | Invalid CSV content (`{\rtf1}`) |
| `data/sources_log.csv` | Empty |

### Generated outputs

The `outputs` directory contains 30 files totalling approximately 0.863 GiB.

Important observations:

- `scenario_results.csv`: 47,916 deterministic scenarios, 80 columns, approximately 459 MB.
- `annual_cashflows.csv`: 479,160 rows, approximately 162 MB.
- `recommendation_scorecard.csv`: approximately 68 MB.
- `battery_cost_sensitivity_matrix.csv`: 809,248 rows, approximately 50 MB.
- Several outputs contain 80–102 columns and repeat the entire base scenario record.
- `scenario_results.csv` serializes `annual_cashflows` inside each row while annual cashflows are also stored in a separate file.
- No generated file contains a schema version, model version, tariff version, cost-data version, solar-resource-data version, generated timestamp, configuration hash, or random seed.
- `monte_carlo_detailed.csv` contains 15,000 runs: 50 selected portfolio scenarios × 300 simulations. This is distinct from the 47,916-row deterministic grid and must be labelled separately.
- `sample_results.csv` is empty.
- Several files retain consumer-misleading columns such as `policy_risk`, `affordability_score`, and `final_viability_score`.

## Current user journey audit

### Navigation

The application renders ten tabs:

1. Build My Plan
2. Recommendation
3. Solar Performance
4. Battery Decision
5. Savings & Payback
6. Energy Flow
7. Risk Check
8. Compare Systems
9. Uncertainty
10. Method & Data

The first seven repeatedly show the same current result from different angles. Streamlit evaluates all tab bodies on each rerun, so this visual separation does not provide computational separation.

Required correction: use a seven-page conditional router:

1. My Plan
2. Battery and Backup
3. Savings
4. Risks
5. Compare Options
6. Advanced Analysis
7. Method and Data

### Inputs

The main form immediately exposes more than twenty fields. The sidebar and main form duplicate state-management code. Battery price fields remain active even when no battery is selected, and both total price and price/kWh are shown simultaneously.

Required correction:

- Quick estimate with consumer inputs only.
- Detailed estimate in optional sections.
- Hide inactive battery fields.
- Show exactly one battery price input mode.
- Add customer type, objective, sizing mode, budget, roof area, and twelve-month profile.
- Show the self-consumption assumption and its screening nature.

### Recommendation

The current decision is fragmented across:

- calculator recommendation text;
- viability rating;
- investment grade;
- profitability status;
- scenario interpretation;
- risk flags;
- app-level plan verdict;
- app-level battery verdict;
- suitability score.

Required correction: one structured `DecisionResult` generated in the core recommendation module and used by every page.

### Actionability

Warnings are mostly labels. They do not consistently quantify a corrective action.

Required correction: each issue must state the problem, why it matters, a specific change, and an approximate impact based on a recalculated comparison.

## Calculation and model audit

### Annual self-consumption approximation

The model maps `Low`, `Medium`, `High`, and `Max` to fixed 45%, 60%, 80%, and 90% self-consumption assumptions. These are not inferred from customer type, monthly seasonality, hourly data, or actual load shape.

Impact:

- Results can appear more precise than the input data supports.
- The same usage assumption is applied to households, schools, shops, and clinics.
- Seasonal mismatch is ignored.

Required correction:

- Rename profiles to consumer descriptions.
- Expose the assumed percentage.
- Allow a custom screening percentage.
- Use monthly consumption distribution for sizing.
- Add an hourly detailed mode later; do not present the annual mode as measured self-consumption.

### Battery dispatch

`calculate_battery_dispatch` uses annual export, annual remaining load, usable capacity × annual cycles, and annual efficiency. It therefore permits solar exported in one season or time of day to offset load at another unrelated time.

Impact:

- Battery charge, discharge, utilisation, savings, and export reduction can be overstated.
- No state of charge exists.
- No charge/discharge power limit exists.
- No outage reserve exists.
- No inverter rating is checked.
- Backup duration cannot be inferred.

Required correction:

- Retain the current logic only as a clearly labelled screening approximation.
- Add a separate backup calculator that checks kW and kWh.
- Add a detailed hourly dispatch module before making engineering claims.

### Energy balance

The current first-year battery example is arithmetically balanced:

`generation = direct use + solar sent to battery + export`

and:

`solar sent to battery = delivered battery energy + battery losses`.

This is necessary but not sufficient: annual balance does not establish temporal feasibility.

### Finance

Observed issues:

- Default discount rate is 0%, making NPV equal undiscounted net benefits minus initial cost.
- Default escalation rates are 0% without a named preset or explanation.
- Replacement costs and residual value are absent.
- Financing is absent.
- Maintenance is charged only on the solar installation cost, not replacements or storage.
- LCOE uses gross generation and includes project cost plus maintenance, but does not distinguish useful delivered energy, battery losses, export value, financing, or replacements.
- Carbon avoided is based on total generation, including exported energy and before battery conversion losses.

Required correction:

- Named financial presets with visible assumptions.
- Replacement schedules.
- Cash and financing comparisons.
- Consistent nominal/real presentation.
- Clear LCOE definitions.
- Operational carbon split between on-site and exported energy.

### Scenario identifiers

Current scenario ID contains only city, solar size, self-consumption case, and battery size.

Verified collision:

- A Lahore 5 kW, 600 kWh/month, PKR 550,000, PKR 55/kWh scenario
- A Lahore 5 kW, 1,200 kWh/month, PKR 900,000, PKR 70/kWh scenario

both receive `Lahore_5KW_Medium_NO_BATTERY`.

Required correction:

- `configuration_hash`: deterministic hash of every normalised assumption.
- `plan_family_id`: city + solar size + battery configuration.
- `run_id`: unique execution identifier.
- `parent_plan_id`: link solar-only and battery variants.

### Validation

Current validation does not fully check:

- negative battery size;
- efficiency and depth-of-discharge bounds;
- negative cycles;
- battery degradation bounds;
- conflicting total and per-kWh cost;
- export rate above import rate;
- implausible solar quote per kW;
- consumption/system mismatch;
- escalation producing future negative tariffs;
- replacement years beyond the analysis period.

Errors are raw exceptions rather than structured messages.

### Duplicated definitions

`SolarProjectResult` has 96 annotations but 16 names are duplicated:

- battery configuration and cost fields;
- project cost;
- direct-use and battery-flow fields;
- IRR.

`get_system_size_label` is defined twice. IRR is calculated twice in `calculate_solar_project`.

## Scoring and product-claim audit

### Composite suitability score

The score combines payback, absolute savings, ROI, absolute NPV, carbon, feasibility, export share, and absolute cost using fixed unvalidated weights.

This creates structural bias:

- large systems receive more savings, NPV, and carbon points;
- absolute cost is treated as affordability without budget or income;
- carbon can improve a financial verdict;
- the same thresholds apply to very different customer types;
- a second `quant_engineering_fit_score` compounds the issue.

Required correction: remove both scores from consumer decisions. Show transparent dimensions with actual values and explicit rules. Preserve legacy scores only in migration/developer outputs.

### Misleading terminology

Required renames:

- `policy_risk` → export dependence or net-billing exposure.
- `affordability_score` → legacy upfront-cost score (developer output only).
- “probability/chance” → estimated frequency from N valid simulated cases, with uncertainty.
- “backup suitable” → only after both power and energy checks pass.

## Data provenance and schema audit

### Tariffs

The current default import tariff (PKR 55/kWh) and export rate (PKR 11/kWh) have:

- no customer category;
- no effective date;
- no source name or URL;
- no tax/fixed-charge treatment;
- no net-billing rule;
- no last-updated date;
- no version.

Until authoritative data is added, these values must be labelled illustrative/manual defaults, not official current tariffs.

### Solar resource

The PVOUT file distinguishes direct site values from interpolated estimates but lacks source date and version. Raw PVOUT is used directly as delivered generation; roof orientation, tilt, shading, soiling, inverter efficiency, wiring, mismatch, availability, and clipping are absent.

Required correction: add explicit system-loss assumptions and distinguish raw PVOUT from expected delivered AC generation.

### Cost data

All cost rows have confidence `C`, no date, and no source. Generator code loads this file and then overwrites parts with hard-coded dictionaries.

Required correction: one versioned cost source and a quote checker based on user-entered components.

## Performance audit

Default Streamlit AppTest observation:

- initial rerun: approximately 4.9 seconds;
- ten tabs;
- fifteen Plotly charts;
- ten dataframes;
- no runtime exception.

The current rerun performs:

- selected solar-only calculation;
- selected battery calculation;
- all alternative sizes and batteries;
- 300 uncertainty calculations;
- sensitivity calculations;
- every chart and table.

Required correction:

- conditional page router rather than `st.tabs`;
- cache only pure data/calculation services;
- generate alternatives only after explicit request or on the Compare Options page;
- run uncertainty only after explicit request;
- store results by configuration hash in session state;
- never load national output CSVs for the live consumer plan.

## Architecture audit

Current boundaries are weak:

- `app.py` contains state, model adaptation, decision thresholds, simulation, charts, formatting, and every page.
- scripts duplicate schema handling and default values.
- no package namespace exists.
- most scripts perform I/O and calculations at import.
- there is no structured logging.
- no schema migration layer exists.

Target package:

```text
greeninvest/
    config/
    core/
    services/
    ui/
    pages/
tests/
```

Rules:

- core calculations do not import Streamlit;
- UI does not reproduce finance or recommendation rules;
- services own orchestration, caching inputs, identifiers, and data access;
- scripts expose `main()` and CLI options;
- model/data versions travel with every result.

## Missing automated tests

No `tests/` directory exists.

Priority coverage:

1. Existing annual model regression values.
2. Energy-balance invariants.
3. Battery limits and zero-battery equivalence.
4. Financial identities and payback ordering.
5. Configuration-hash sensitivity.
6. Validation messages.
7. Correct self-consumption enum values.
8. Optional analysis not running before request.
9. Inactive battery inputs hidden.
10. Consumer tables not exposing backend column names.
11. Mobile layout checks.

## Recommended implementation priority

### P0 — correctness and safety

- Freeze current behavior with regression tests.
- Remove duplicated fields/functions/calculations.
- Add structured identifiers and validation.
- Rename misleading consumer terms.
- Stop eager advanced calculations.
- Remove composite scores from consumer decisions.
- Add explicit screening limitations and tariff/source dates.

### P1 — practical decision workflows

- Seven-page conditional navigation.
- Quick/detailed input modes.
- Twelve-month consumption entry and chart.
- Objective-aware automatic sizing with export, budget, and roof constraints.
- Single structured decision engine.
- Backup planner with kW and kWh checks.
- Replacement-cost handling.

### P2 — financial and procurement workflows

- Installer quote completeness and unit-cost checker.
- Cash versus financing.
- Saved local plans and configuration export.
- Concise report export.

### P3 — detailed engineering model

- Hourly load/generation ingestion.
- Stateful battery dispatch.
- Charge/discharge power limits.
- Outage reserve and solar recharge.
- Detailed losses and clipping.

The detailed model is deliberately later because an unvalidated synthetic hourly model would create a new form of false precision.

## Acceptance standard for this refactor

The refactor is successful when:

- a user receives one consistent recommendation;
- the recommended size is derived from their objective and constraints;
- battery finance and backup are separate verdicts;
- all advanced analysis is opt-in;
- every result identifies the model, data, tariff, and configuration used;
- consumer pages show no opaque score;
- limitations are visible where decisions are made;
- regression, invariant, validation, UI, lint, and format checks pass.

---

## Source: `AUDIT_V3.md`

# GreenInvest Pakistan — V3 correctness audit

> Historical baseline only. This document describes defects reproduced before
> the current correctness implementation and is superseded by the production
> contracts and regression tests in this repository.

Audit date: 2026-07-17
Audited model: `2.0.0-screening`
Status when captured: pre-V3 implementation

## Executive finding

The observed contradiction is reproducible. The live application has one monthly
screening energy model, but it does not have one decision contract. Solar sizing,
battery economics, outage backup, comparison, and page wording are joined only
after calculation. As a result, a selected configuration can be described as a
reasonable fit even when it fails a backup target by more than 9 hours and the
raw annual-energy load match is more than twice the largest priced candidate.

The immediate defects are architectural, not visual:

1. The optimiser varies only solar kW. It carries the selected battery kWh,
   battery cost, reserve, discharge limit, and inverter rating into every
   candidate.
2. Backup inputs and results live on the Battery & backup page. They never enter
   candidate eligibility or the decision engine.
3. The cost catalogue ends at 20 kW. `recommend_size()` evaluates only catalogue
   sizes, but reports the nearest evaluated 20 kW candidate in the field named
   `load_matched_size_kw` when the actual load match is 42.1 kW.
4. The decision engine compares the selected plan to that capped candidate and
   emits `SELECTED_SIZE_FITS` because both rows are the same.
5. The billing result folds maintenance into “bill after solar”; it therefore
   mixes a utility-bill result with an investment cashflow.
6. Low export share is labelled “export dependence” and can be presented as a
   positive result even when most demand is still bought from the grid.

## Reproduction before changing code

The following inputs reproduce the screenshot values and the contradictory
decision:

| Input | Reproduced value |
|---|---:|
| Location | Rawalpindi/Islamabad |
| Province | Punjab/ICT |
| Customer type | Household |
| Load input | 4,520 kWh/month for all 12 months |
| Annual demand | 54,240 kWh |
| Load source | Average monthly estimate |
| Load profile | Mixed daytime and evening use |
| Primary goal | Reduce electricity bill |
| Selected solar | 20 kW |
| Solar quote | PKR 1,800,000 |
| Selected battery | 30 kWh |
| Battery quote | PKR 2,000,000 |
| Battery efficiency | 90% |
| Depth of discharge | 80% |
| Backup reserve | 20% |
| Battery discharge limit | 10 kW |
| Selected inverter | 20 kW |
| Budget | PKR 5,000,000 |
| Import tariff | PKR 55/kWh, illustrative |
| Export rate | PKR 11/kWh, illustrative |
| Critical outage load | 5.9 kW |
| Required backup | 12 hours |
| Solar available for recharge | 8 kW |
| PVOUT | 1,500 kWh/kW/year |
| Combined screening losses | 14.34% |
| Analysis | 15 years, 10% discount rate |

Reproduced outputs from the pre-V3 code:

| Output | Pre-V3 result |
|---|---:|
| Raw annual-energy load match | 42.1 kW |
| Field labelled load-matched size | 20.0 kW |
| Evaluated recommendation | 20 kW solar + 30 kWh battery |
| Backup duration | 2.7458 hours, displayed as 2.7 |
| Required nominal battery | 131.1111 kWh, displayed as 131.1 |
| Minimum inverter | 7.375 kW, displayed as 7.4 |
| Backup energy verdict | Fails |
| Incremental battery NPV | PKR 149,677 |
| Incremental battery IRR | 11.16% |
| Decision code | `SELECTED_SIZE_FITS` |
| Headline | “Your selected size is a reasonable screening fit” |
| Confidence | Low |

The 5.9 kW critical load explains all three backup figures:

```text
Usable fraction = (80% depth of discharge − 20% reserve) = 60%
Delivered battery energy = 30 × 60% × 90% = 16.2 kWh
Full-charge duration = 16.2 / 5.9 = 2.75 hours
Required nominal battery = (5.9 × 12) / 90% / 60% = 131.1 kWh
Minimum continuous inverter = 5.9 × 1.25 = 7.375 kW
```

The 42.1 kW result is:

```text
Delivered yield = 1,500 × (1 − 14.34%) ≈ 1,288.7 kWh/kW/year
Annual-energy load match = 54,240 / 1,288.7 ≈ 42.1 kW
```

### Why the selected plan became the recommendation

`scenario_service.recommend_size()` takes its solar-size list directly from
`default_costs.csv`, whose maximum is 20 kW. It calculates the uncapped raw load
match correctly, but then:

- evaluates only the eleven catalogue sizes from 1 to 20 kW;
- passes the same selected 30 kWh battery, battery price, and inverter-related
  configuration into every candidate;
- chooses the 20 kW candidate for bill reduction;
- assigns the nearest evaluated candidate (20 kW) to
  `SizingRecommendation.load_matched_size_kw`;
- compares this 20 kW candidate with the user-selected 20 kW plan; and
- emits `SELECTED_SIZE_FITS`.

No 42.1 kW priced candidate, battery-size alternative, inverter-size
alternative, or backup-compliant combination was evaluated.

## Complete pathway inventory

### Live recommendation pathways

1. `app.py` loads data, owns navigation, renders an editable sidebar form, and
   calls `ui.state.quick_update()`.
2. `pages/my_plan.py` owns a second editable plan form. On submit it calls
   `ui.state.set_plan_config()`.
3. `ui.state.ensure_analysis()` calls
   `services.scenario_service.build_analysis_bundle()`.
4. `build_analysis_bundle()` calculates:
   - one solar-only selected-size plan;
   - one selected-size plan with the selected battery;
   - a solar-only catalogue sweep carrying the selected battery when enabled;
   - one `DecisionResult`; and
   - one risk list.
5. `scenario_service._choose_candidate()` ranks by the primary goal.
6. `core.recommendations.build_decision()` converts the selected-versus-ranked
   comparison into `SELECTED_SIZE_FITS`, `CONSIDER_ALTERNATIVE_SIZE`, or a
   related consumer headline.
7. `pages/compare.py` separately invokes
   `comparison_service.generate_comparison()` only when requested. It uses its
   own ranking labels and does not change the main decision.
8. `pages/battery_backup.py` separately calculates backup and incremental
   battery economics. It does not modify the recommendation.
9. `pages/advanced.py` separately runs sensitivity or uncertainty against the
   selected configuration. It does not modify the recommendation.

Recommendation wording is therefore created in two places:

- the canonical-looking main wording in `core/recommendations.py`;
- comparison option labels and sorting in
  `services/comparison_service.py`.

Backup, sensitivity, quote checking, and risks can disagree with the main
headline because none is a constraint input to `_choose_candidate()`.

### Solar sizing calculations

- Raw load match:
  `annual_consumption / (PVOUT × retained_loss_fraction)` in
  `scenario_service.recommend_size()`.
- Candidate sizes: only `system_size_kw` values in `data/default_costs.csv`.
- Roof limit:
  `roof_area × usable_roof_percent / PANEL_AREA_M2_PER_KW`.
- Budget candidate filter: solar reference cost adjusted by one quote factor,
  plus the selected battery cost.
- Fastest payback: minimum simple payback, then maximum NPV.
- Highest NPV: maximum cash NPV.
- Lowest export: minimum `export_dependence_percent`.
- Bill-reduction objective: highest first-year value currently labelled bill
  savings, subject to an export-share filter.
- Fixed-budget objective: maximum NPV among affordable candidates.
- Backup objective: solar size nearest the annual-energy load match; no backup
  result is inspected.

The cost service interpolates by using the nearest catalogue cost per kW for
non-exact sizes. It does not disclose interpolation versus extrapolation.

### Battery ranking calculations

There is no live battery-size ranking. The selected battery is carried into:

- every sizing candidate;
- the selected-with-battery result;
- all comparison candidates;
- sensitivity and uncertainty variants.

The Battery & backup page compares only:

- selected solar without battery; and
- the same solar with the selected battery.

`calculate_incremental_battery_finance()` calculates incremental NPV, IRR,
simple and discounted payback, break-even purchase price, lifetime shifted
energy, and initial purchase cost per shifted kWh. The last metric is correctly
named “purchase cost per shifted kWh” in the model but is not a full LCOS.

### Backup calculations

The only backup calculation is `core/battery_model.calculate_backup()` called
from `pages/battery_backup.py`.

It checks:

- energy duration from nominal kWh, depth of discharge, reserve, and efficiency;
- inverter continuous rating using a 1.25 screening multiplier;
- battery discharge kW; and
- one recharge-hours estimate.

It does not check inverter surge, battery surge, C-rate, temperature, expected
state of charge, degradation cases, daytime load competing for recharge,
seasonal recharge, consecutive outages, or outage-unserved energy.

Backup inputs are page-local session values. They are absent from `PlanConfig`,
the configuration hash, candidates, constraints, and the main decision.

### Energy and grid-import calculations

`core/solar_model.calculate_monthly_energy()` is the single live monthly energy
calculation. It uses fixed monthly solar shares and a synthetic direct-use
fraction. For each month:

- generation is PVOUT after multiplicative screening losses;
- direct use is capped by load and the assumed coincident fraction;
- surplus is available to the battery;
- battery delivery is limited by nominal size, depth of discharge minus
  reserve, cycle cap, discharge power, efficiency, and remaining load;
- export is residual solar; and
- grid import is residual load.

The model does explicitly calculate grid-import kWh. It does not calculate
curtailment, stored-energy change, or outage-unserved energy, so the requested
three-ledger identities cannot all be audited from the current row type.

The same `(depth of discharge − reserve)` capacity is used for ordinary battery
shifting, so the reserve is withheld from financial dispatch. However the
backup page also assumes an outage begins with the non-reserved dispatch portion
fully available. The code has no shared state-of-charge policy, so reserve is
not literally spent twice in the monthly arithmetic, but financial cycling and
full-charge backup claims are not reconciled to one dispatch state.

### Billing and finance calculations

`core.finance.calculate_financials()` is the single live financial calculator.
It calculates annual grid-import kWh explicitly, then:

- avoided import value = direct solar plus battery delivery times the flat
  tariff;
- export credit = export times export rate;
- gross benefit = avoided import value plus export credit;
- operating cashflow = gross benefit minus maintenance and replacements;
- bill before = annual demand times flat tariff;
- bill after = grid-import energy cost minus export credit plus maintenance.

The final line is incorrect terminology and reconciliation: maintenance is not
a utility-bill component. Fixed charges, demand charges, taxes, surcharges,
minimum bills, settlement caps, prohibited offsets, carry-forward credits, and
monthly bill rows do not exist.

Financing is modelled with down payment, interest, term, fee, grace period, and
balloon payment. Financing NPV is a separate result, but financing payments are
not part of a complete year-by-year investment ledger exposed to consumers.

### Tariff sources

- Defaults come from `greeninvest/config/tariffs.py`.
- The form may override import and export rates.
- `PlanConfig` stores only one flat import rate and one flat export rate.
- `data/assumptions.csv` and `data/sources_log.csv` provide disclosure records,
  not a tariff calculation engine.
- The current records are intentionally illustrative and not verified official
  current tariffs.

There is no versioned tier/TOU/fixed/demand/tax/export-settlement record used by
the calculator.

### Equipment-cost sources and candidate limits

- Solar reference costs: `data/default_costs.csv`, 1–20 kW.
- Selected solar cost: user quote.
- Non-selected reference cost: catalogue price multiplied by the selected
  quote-to-reference factor.
- Battery cost: one user-entered total cost; there is no battery catalogue.
- Inverter cost: included implicitly in solar price; no inverter catalogue or
  incremental size price.
- Replacement costs: `ReplacementAssumptions` defaults or user settings.

The hard candidate ceiling is the 20 kW solar catalogue maximum. Battery and
inverter each have an effective candidate count of one.

### Confidence rules

`core.recommendations._confidence()` uses one points-based rule:

- 12-month load data improves confidence;
- manually entered tariffs improve confidence;
- entered roof area improves confidence; and
- a non-default load profile improves confidence.

It returns Low or Moderate only. It does not separately score load, solar
resource, tariff, cost, battery, backup, or decision confidence. It measures
input completeness, but is not connected to recommendation strength or output
precision.

### Input state and duplication

`PlanConfig` in Streamlit session state is the intended source of truth, but:

- `app.py` exposes editable quick inputs in the sidebar;
- `pages/my_plan.py` exposes editable versions of the same essential inputs;
- widget keys are cleared after a plan update to force rehydration;
- detailed load values can remain logically incompatible when estimate modes
  change;
- page-local backup inputs are not part of `PlanConfig`;
- advanced and comparison outputs are separately cached in session state.

There is no explicit unsaved-change flag, last-calculated snapshot, calculation
timestamp, reset/restore workflow, or saved-plan store.

### Legacy and research use

- Live pages do not import `calculator.py`.
- `tests/test_legacy_regression.py` imports it to protect historical outputs.
- `sensitivity_analysis.py` imports `calculator.py`, retaining a second model
  world.
- Root research scripts otherwise call `research_service.py` or the V2
  screening core.
- Several scripts still default to an old CSV-style path or accept legacy
  migration inputs rather than defaulting uniformly to versioned V2 Parquet.
- Legacy opaque scores remain in root `calculator.py`, isolated from the live
  pages but not under a `legacy/` directory.

### Page disagreements

- **My Plan** can show `SELECTED_SIZE_FITS` without a backup constraint.
- **Battery & backup** can show backup failure for the same plan.
- **Savings** calls a value containing maintenance “bill after” and “bill
  savings”.
- **Risks** reports warnings but cannot invalidate the main recommendation.
- **Compare** uses a separate objective sorting pathway and identical selected
  battery assumptions.
- **Advanced** analyses only the selected plan and may report positive-NPV
  frequencies without testing requirement compliance.
- **Methodology** documents screening limitations but cannot prevent stronger
  page wording.

## Root cause decision table

| Contradiction | Direct cause | Required correction |
|---|---|---|
| 42.1 kW load match shown beside 20 kW “load-matched” field | Nearest evaluated candidate stored in a field named load match | Keep raw load match separate from catalogue maximum and disclose unsupported range |
| 30 kWh selected and “recommended” | Battery size is never varied | Joint solar/battery/inverter candidate generation |
| Backup fails but overall fit passes | Backup result never enters eligibility | Requirement modes plus mandatory constraint filtering |
| Positive battery economics can dominate a backup failure | Financial and backup verdicts have no combined contract | Separate financial, backup, and combined plans |
| Low export treated as broad independence | Export share is named export dependence | Show self-consumption, solar fraction, grid dependence, export share, and bill offset separately |
| Remaining grid bill unclear | Maintenance is included in “bill after” | Separate energy bill ledger from operating and investment cashflows |
| Low confidence with green language | Confidence does not gate language | Dimensioned confidence and qualified decisions |
| Sidebar and form can diverge | Two editable widget sets | Read-only sidebar and explicit draft/calculated state |

## V3 implementation boundary

The V3 refactor must make the decision contract and ledgers authoritative for
every page. No page may reconstruct eligibility or financial formulas. Legacy
annual-score compatibility may remain available only under `legacy/`; it must
not be imported by live code.

---

## Source: `CONSUMER_DECISION_AUDIT.md`

# GreenInvest Pakistan — Consumer Decision Audit

**Audit date:** 18 July 2026
**Scope:** pre-redesign V3 implementation
**Purpose:** preserve a factual baseline before the correctness-first product
redesign. This document describes the application as it existed before Phase 1;
it is not a statement of the intended final behavior.

## Executive finding

The current application performs substantial and mostly traceable engineering
calculation, but it does not yet produce one clear consumer decision.

The main reason is a mismatch between the product flow and the calculation
engine. A person asking for a recommendation must first choose a solar size,
battery size, inverter size, and quotations. Those are the answers the product
is meant to recommend. The UI then displays the entered plan, several objective
plans, and alternatives with competing labels. When no plan satisfies all
mandatory constraints, the decision layer can still place a non-compliant
financial plan in `recommended_configuration`. That makes the visible answer
ambiguous at best and unsafe at worst.

The redesign must preserve the useful calculations and advanced evidence while
changing the contract to:

1. collect the household or business need;
2. search all credible, priced, physically eligible configurations;
3. return one overall verdict and one primary plan;
4. explain solar, battery, inverter, bill, backup, and quote verdicts
   individually;
5. move alternatives and technical evidence behind secondary tabs.

## 1. Existing consumer workflow

The application currently exposes seven top-level pages:

1. My Plan
2. Battery & Backup
3. Savings
4. Risks
5. Compare Options
6. Advanced Analysis
7. Methodology & Data

`My Plan` starts with an essential-input form. The user presses **Calculate my
plan**, after which a selected-plan result, objective recommendations, metrics,
warnings, and exports are shown. The remaining pages inspect the last calculated
bundle. Draft edits are intentionally separate from calculated results, uploads
require an explicit apply action, reset requires confirmation, and saved-plan
loading returns data to the draft. Those state behaviors are good foundations
that should be retained.

The workflow is not input-first enough for a consumer decision because the
essential form mixes the user's need with a proposed technical solution and its
price. It also distributes related functions across too many pages.

## 2. Consumer input inventory

### Inputs presented as essentials

- City
- Customer type
- Consumption input mode
- Average monthly electricity use
- Primary objective
- Battery purpose
- Selected solar capacity
- Solar quotation
- Inverter continuous output
- Maximum upfront budget
- Battery capacity, quotation, discharge limit, and emergency reserve when a
  battery purpose is selected
- Backup priority, critical running load, critical surge load, and required
  duration when a backup purpose is selected

The selected equipment and quotation fields are appropriate for checking an
installer quote, but not for recommendation mode.

### Monthly usage and profile inputs

- Daytime-use profile
- Direct daytime-use assumption
- Twelve monthly consumption values or a validated monthly CSV

### Requirements and limits

- Budget priority
- Measured roof area and roof priority
- Maximum export share and export-limit priority
- Appliance-level critical-load table
- Backup requirement priority

### Tariff, finance, and pricing assumptions

- Import energy rate
- Fixed monthly charge
- Export credit rate
- Tax percentage
- Financial preset
- Analysis period
- Manual-tariff confirmation
- Minimum monthly bill
- Commercial solar estimate
- Commercial battery estimate
- Inverter upgrade allowance

### Advanced-analysis controls

- Sensitivity-analysis action
- Number of uncertainty simulations
- Random seed

### Material missing inputs

- Recommend-system versus check-installer-quote mode
- Current average monthly bill
- Desired post-solar average bill or desired reduction percentage
- Desired peak-month bill
- Bill-target priority: mandatory, preferred, or not required
- Quote equipment details and quote-level inclusions separated from general
  assumptions

## 3. Recommendations and answers currently displayed

The current UI can display all of the following:

- the user's selected configuration;
- a top-level decision headline and internal decision code;
- the configuration stored as `recommended_configuration`;
- a financial recommendation;
- a backup recommendation;
- a combined recommendation;
- selected, financial, and combined plans in comparison views;
- up to eight alternative configurations;
- battery and inverter sizing roles or required values;
- financial, energy, billing, backup, confidence, constraint, and data-quality
  outputs.

The amount of evidence is valuable. The problem is that these items compete for
the role of “the answer.” The redesigned main page must show only the selected
user's primary plan and at most six decision metrics. Alternatives, scenario
tables, sensitivity outputs, and ledgers must remain available in secondary or
advanced tabs.

## 4. Baseline candidate generation

### Default Lahore case

Generated solar sizes:

`1, 2, 3, 4, 5, 5.7, 6, 7, 8, 10, 15`, followed by every even size from
`20` through `100` kW.

Generated battery sizes:

`0` kWh.

Generated inverter sizes:

`1, 3, 5, 6, 8, 10, 12, 15, 20`, followed by every `5` kW from `25` through
`100`.

Counts:

| Stage | Count |
|---|---:|
| Solar sizes | 52 |
| Battery sizes | 1 |
| Inverter sizes | 25 |
| Naive Cartesian combinations | 1,300 |
| Physically eligible after heuristic pruning | 20 |
| Priced | 21 |
| Budget eligible | 10 |
| Fully evaluated | 21 |
| Fully compliant | 21 |

Only 21 of 1,300 combinations are fully evaluated. This reduction is not solely
strict physical elimination; it includes heuristic pruning.

### Pruning and optimality risk

The service currently:

- retains all solar sizes up to 20 kW, selected 10 kW checkpoints above that,
  and a small neighborhood around an estimate;
- retains a small neighborhood of battery sizes around a computed requirement;
- retains only one or two inverter sizes around minimum needs.

These choices can be useful performance heuristics, but they do not prove that a
discarded priced and physically valid configuration is dominated. A lower-cost
or more compliant plan can therefore be removed before full evaluation. The
redesign must either fully evaluate every priced, physically eligible candidate
or remove a candidate only with an auditable strict-dominance proof.

## 5. Baseline decision and billing behavior

For the default Lahore case, the application returned internal code
`COMBINED_PLAN_FOUND` and a preliminary headline. The selected plan was 5 kW
solar without a battery, while both the financial and combined recommendations
were 15 kW without a battery.

Selected-plan outputs:

| Measure | Baseline value |
|---|---:|
| Annual bill before solar | PKR 396,000.00 |
| Annual bill after solar | PKR 161,155.41 |
| Annual grid import | 3,432.44 kWh |
| Upfront cost | PKR 550,000.00 |
| NPV | PKR 1,437,505.23 |
| Simple payback | 2.333 years |

### Bill formula and ledger

The energy ledger calculates load served directly by solar, battery charging and
discharging, grid import, export, curtailment, and outage-related shortfall.
Grid import is calculated as remaining load after eligible solar and battery
supply. The billing ledger then applies the configured import rate, fixed
charge, eligible export credit, tax, and minimum-bill treatment. Outage
shortfall remains separate from billed grid import.

This explicit ledger is a strength and must remain the source of bill values.
The redesign should add a current-bill benchmark and post-solar bill targets
without replacing ledger-derived bill calculations.

## 6. Exact Rawalpindi / Islamabad edge case before redesign

The audited configuration used:

- monthly electricity use: 4,520 kWh;
- selected solar: 20 kW;
- selected solar quotation: PKR 1,800,000;
- selected battery: 30 kWh;
- selected battery quotation: PKR 2,000,000;
- inverter continuous output: 20 kW;
- critical surge load: 30 kW;
- maximum budget: PKR 5,000,000, mandatory;
- backup target: 12 hours, mandatory;
- critical running load: 5.9 kW;
- critical surge load: 7.0 kW in the backup sizing inputs;
- maximum recharge window: 3 hours.

Generated solar sizes contained the standard set, the input-neighborhood value
`42.1`, and every even size from 20 through 100 kW.

Generated battery sizes were:

`0, 2.5, 5, 7.5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 80, 100, 130, 135, 140`.

The set omitted 12.5 kWh and multiple 5 kWh increments such as 35, 45, 55, 65,
70, 85, 90, and 95 kWh.

Generated inverter sizes were:

`3, 5, 6, 7, 8, 10, 12, 15, 20`, followed by every 5 kW from 25 through
100.

Counts:

| Stage | Count |
|---|---:|
| Naive Cartesian combinations | 23,400 |
| Physically eligible after heuristic pruning | 86 |
| Priced | 87 |
| Budget eligible | 15 |
| Fully evaluated | 87 |
| Fully compliant | 0 |

Pre-redesign result:

- decision code: `NO_FULLY_COMPLIANT_PLAN`;
- `recommended_configuration`: 30 kW solar + 30 kWh battery + 20 kW
  inverter, taken from the financial objective despite not satisfying all
  mandatory requirements;
- financial option: 30 kW + 30 kWh + 20 kW;
- backup option: 42 kW + 135 kWh + 20 kW;
- combined option: none.

Selected-plan outputs:

| Measure | Baseline value |
|---|---:|
| Annual bill before solar | PKR 2,983,200.00 |
| Annual bill after solar | PKR 1,792,944.14 |
| Annual grid import | 33,484.15 kWh |
| Upfront cost | PKR 3,800,000.00 |
| NPV | PKR 7,114,391.00 |
| Simple payback | 3.108 years |
| Estimated backup duration | 2.746 hours |
| Required battery capacity | 131.111 kWh |

This is the critical baseline failure. The final product must return **NO
FEASIBLE PLAN** for the mandatory requirements, must not silently promote the
invalid financial configuration, and must explain the binding budget, backup,
and sizing gaps. A nearby feasible plan may be shown only as an explicitly
labelled relaxation or comparison.

## 7. Pricing and confidence audit

Candidate costs can come from reference rows, interpolation, commercial
per-unit estimates, or user quotations, and those sources are retained in the
calculation evidence. However, large configurations can be automatically priced
from low-confidence curves and then compete as though their evidence were
equivalent to a direct quote or a close reference match.

The redesigned contract needs an explicit price-confidence verdict for every
presented plan. Low-confidence pricing may support a screening answer, but the
consumer must see the condition and the plan must not be described as a
quote-grade recommendation.

## 8. Research and deterministic-generation mismatch

The scenario generator currently invokes the full recommendation bundle for
each row even when the task is to calculate one exact configuration. It also
derives load from system size (`max(100, system_size × 120)`), coupling demand
to the equipment being tested. This can obscure model behavior and makes
deterministic research outputs harder to interpret.

The corrected generator must:

- calculate exactly the requested configuration for exact-config runs;
- accept load independently from equipment size;
- use explicit CLI grids for solar, battery, inverter, and load;
- reserve the optimizer for recommendation runs;
- include configuration hash, model version, schema version, tariff version,
  cost-data version, and deterministic seed where applicable.

## 9. V2 filenames and schema drift

The following V2 output defaults remain in the research scripts:

- `analysis_overview_v2.csv`
- `battery_summary_v2.csv`
- `battery_break_even_v2.csv`
- `tariff_break_even_v2.csv`
- `objective_ranking_v2.csv`
- `quality_report_v2.csv`
- `portfolio_sensitivity_v2.csv`

One sensitivity description also still says V2. These must migrate to V3
filenames with explicit compatibility notes where readers may depend on the old
names.

## 10. UI, accessibility, and browser baseline

The application uses a high-contrast light palette and input-first form, but it
has several product risks:

- the compact header can exceed the requested approximately 100 px;
- broad popover/listbox CSS selectors can affect unrelated Streamlit controls;
- visible mojibake exists in headings and units;
- page count and information density are too high;
- candidate-count implementation detail is shown prominently during ordinary
  calculation;
- tables and charts compete with the decision instead of supporting it;
- the Playwright configuration reuses an existing server, which can test stale
  code;
- only one configured Edge browser project exists;
- `package.json` does not provide the required `npm test` gate;
- `app.py` uses an `importlib.reload` compatibility workaround that must be
  removed once imports are coherent.

Baseline screenshots:

- `docs/screenshots/baseline/01-my-plan.png`
- `docs/screenshots/baseline/02-battery-backup.png`
- `docs/screenshots/baseline/03-savings.png`
- `docs/screenshots/baseline/04-risks.png`
- `docs/screenshots/baseline/05-compare-options.png`
- `docs/screenshots/baseline/06-advanced-analysis.png`
- `docs/screenshots/baseline/07-methodology-data.png`

## 11. Baseline verification

Before redesign changes:

- Python tests: **111 passed** in 30.24 seconds.
- Existing Playwright tests: **5 passed** in 24.3 seconds.

The existing browser suite covers draft state, calculate behavior, dropdown
anchoring, mobile horizontal overflow, navigation, and browser-console errors.
It does not yet provide the required matrix across page scale, sidebar state,
all four final pages, and all supported browser engines.

## 12. Required acceptance principles

The redesigned implementation will be considered correct only when:

- recommendation mode never requires the consumer to choose the answer;
- quote-check mode evaluates the entered quote and compares it with the
  independently recommended plan;
- one structured verdict contract drives the main page;
- no invalid plan is placed in the recommendation field;
- mandatory targets cannot be silently relaxed;
- every displayed bill value comes from the explicit ledger;
- every displayed plan is fully evaluated and carries price confidence;
- candidate coverage is exhaustive or exclusions have a strict-dominance proof;
- the main page displays only the current user's primary plan;
- advanced outputs remain available on secondary tabs;
- draft state never masquerades as calculated state;
- research generation and V3 artifacts are deterministic and traceable;
- the complete compile, unit, lint, format, type, npm, and browser gates pass.

## 13. Post-redesign verification

Completed on 18 July 2026:

| Audited requirement | Implemented result |
|---|---|
| Consumer decision contract | One `DecisionResult` provides an overall verdict, headline, action, configuration, reasons, risks, confidence, individual verdicts, and one recommended plan or no feasible plan |
| Recommendation mode | Collects needs, bill target, backup target, budget, roof, tariff, and finance evidence; it does not ask the consumer to choose solar, battery, or inverter first |
| Quotation-check mode | Calculates the exact entered solar, battery, inverter, and quoted prices, then keeps the independent recommendation and quote assessment separate |
| Post-solar bill target | Supports financially sensible, average-bill, percentage-reduction, and peak-month modes with informational or mandatory treatment |
| Mandatory failures | Cannot produce unqualified `YES`; a missing compliant plan becomes `NO FEASIBLE PLAN` |
| Main product | My Decision shows only one plan and the consolidated verdict before six plain-language metrics |
| Secondary outputs | Battery evidence has its own workspace; options, bills, risks, and advanced analyses have dedicated secondary tabs |
| Candidate ranges | Solar includes every 2 kW from 20–100; storage includes 12.5 and every 5 kWh through 100 plus custom requirements; inverter sizes extend through 100 kW |
| Search correctness | Only safe pruning remains; a controlled-grid exhaustive-equivalence test verifies the same winner and plan roles |
| Pricing | Every plan records source and confidence; unpriced plans cannot win financial ranking; commercial estimates are explicitly provisional |
| Research generator | Calculates one specified configuration without invoking recommendation search; load and equipment axes vary independently |
| V3 migration | New research artifacts use only the required V3 filenames and include version, timestamp, provenance, identity, and seed metadata |
| State | Open, change, revert, navigation, upload, saved-plan load, reset, and Calculate follow the explicit draft contract |
| Browser coverage | 20 tests pass across Chromium, Edge, Firefox, and WebKit, including 80/100/125% zoom, sidebar states, mobile overflow, dropdown geometry, and scroll stability |

The exact reproduced Rawalpindi/Islamabad result is in
[`V3_RESULTS.md`](engineering-history.md). Candidate and timing measurements are in
[`docs/performance.md`](../performance.md). Before and after images are
listed in [`docs/screenshots/README.md`](../index.md).

Final gates:

- `python -m compileall .`: passed;
- `python -m pytest`: 146 passed in 152.39 seconds;
- `python -m ruff check .`: passed;
- `python -m ruff format --check .`: 74 files formatted;
- `python -m mypy greeninvest`: 51 source files passed; and
- package `test` script: 20 browser tests passed in 4.3 minutes.

The Codex runtime did not include an `npm` executable, so the identical
`package.json` test script was invoked with its bundled pnpm runner.

---

## Source: `DECISION_INTERPRETATION_AUDIT.md`

# GreenInvest V3 Decision Interpretation Audit

Audit date: 18 July 2026
Audited commit: `cd6bcad`

## Scope

This audit reproduces the remaining consumer-decision defect before corrective
code changes. It does not challenge the monthly energy ledger, billing ledger,
candidate ranges, safe pruning, deterministic generation, or V3 output
migration.

## Reproduced Rawalpindi/Islamabad case

| Input | Value |
|---|---:|
| Monthly electricity use | 4,520 kWh |
| Selected solar | 20 kW |
| Solar quotation | PKR 1,800,000 |
| Selected battery | 30 kWh |
| Battery quotation | PKR 2,000,000 |
| Critical continuous / surge load | 5.9 / 7.0 kW |
| Mandatory backup target | 12 hours |
| Selected inverter continuous / surge | 20 / 30 kW |
| Mandatory budget | PKR 5,000,000 |
| Import / export rate | PKR 55 / 11 per kWh |

The fixture retains the then-default entered actual bill of PKR 33,000/month.
The flat tariff ledger reconstructs PKR 248,600/month from 4,520 kWh ×
PKR 55/kWh, exposing a separate bill-reconciliation gap.

### Current calculated evidence

| Evidence | Current value |
|---|---:|
| Selected project cash NPV | PKR 7,114,391.01 |
| Selected project simple payback | 3.1081 years |
| Modelled bill before solar | PKR 248,600.00/month |
| Modelled bill after selected plan | PKR 149,412.01/month |
| Remaining grid purchases | 33,484.1541 kWh/year |
| Selected-battery duration | 2.7458 hours |
| Required nominal battery | 131.1111 kWh |
| Financial comparison | 58 kW solar, no battery, 55 kW PV inverter |
| Financial-comparison cash NPV | PKR 19,841,172.36 |
| Backup comparison | 42 kW solar, 132.5 kWh battery, 34 / 51 kW inverter |
| Backup-comparison cost | PKR 13,507,500 |
| Additional budget for that comparison | PKR 8,507,500 |
| Fully compliant combined plan | None |

The current consumer result is:

- overall verdict: `NO FEASIBLE PLAN`;
- decision code: `NO_FULLY_COMPLIANT_PLAN`;
- Solar installation: `NO`;
- Recommended solar size: `UNCERTAIN`;
- Battery for financial savings: `NOT ENOUGH INFORMATION`; and
- Backup target: `NOT MET`.

The solar, sizing, and battery-finance interpretations do not follow from the
available domain evidence.

## Exact contamination path

1. `build_recommendation_bundle()` constructs `combined_pool` from candidates
   whose single `all_mandatory_constraints_met` flag is true
   (`greeninvest/services/candidate_service.py:921`).
2. The Rawalpindi case has no candidate that simultaneously passes the
   mandatory 12-hour backup and PKR 5 million budget, so the bundle stores
   `combined_plan=None`
   (`greeninvest/services/candidate_service.py:1017`).
3. `build_v3_decision()` assigns
   `decision_plan = recommendations.combined_plan`
   (`greeninvest/core/recommendations.py:851`). The variable named
   `decision_plan` therefore means “fully combined-compliant plan,” not “best
   evidence for every decision domain.”
4. When that value is `None`, the overall branch returns
   `OverallVerdict.NO_FEASIBLE_PLAN`
   (`greeninvest/core/recommendations.py:869-870`). Combined infeasibility is a
   valid fact, but it is treated as the primary investment answer.
5. The same `None` value is passed into `_individual_verdicts()`
   (`greeninvest/core/recommendations.py:968`).
6. `_individual_verdicts()` immediately maps `decision_plan is None` to
   `solar_status = ComponentStatus.NO`
   (`greeninvest/core/recommendations.py:375-376`). This branch does not inspect
   the solar-only NPV, payback, bill reduction, grid purchases, roof, or
   solar-specific constraints.
7. The same combined-plan absence maps solar size to `UNCERTAIN`
   (`greeninvest/core/recommendations.py:406`) even though the engine has a
   42.0956 kW annual-energy match and a provisional 58 kW financial estimate.
8. It also maps battery finance to `NOT_ENOUGH_INFORMATION`
   (`greeninvest/core/recommendations.py:445-446`) before comparing the
   available solar-only and solar-plus-battery cashflows.

## Root cause

`combined_plan` has three incompatible responsibilities:

1. proof that one configuration satisfies every mandatory requirement;
2. source of the overall consumer investment verdict; and
3. source of every component verdict.

The first responsibility is correct. The second and third cause the defect.
Absence of a fully combined plan proves only combined infeasibility. It does
not prove that solar is financially unsuitable, that battery economics are
unknown, or that no useful sizing range exists.

The contamination is therefore an interpretation-layer error, not an
energy-ledger, billing-ledger, candidate-generation, or safe-pruning error.

## Secondary interpretation defects

- **Solar:** combined backup/budget failures override positive solar evidence.
- **Battery finance:** availability of a combined plan is used as a
  precondition for incremental economics.
- **Backup:** only the selected duration and one least-cost full-target
  comparison are promoted; practical intermediate targets are absent.
- **Budget:** the selected quotation’s budget pass and full-backup plan’s
  budget failure are collapsed into one reference-plan choice.
- **Solar sizing:** differing credible objectives become “uncertain” rather
  than a provisional range with reasons.
- **Inverter architecture:** one `inverter_rating_kw` is used for PV conversion
  and backup power, making the 42 kW backup comparison carry a 34 / 51 kW
  inverter even though critical load requires about 7.4 / 7.7 kW.
- **Bill baseline:** the entered bill is stored but the displayed baseline is
  tariff-derived without a prominent reconciliation gap.

## Correction boundary

The correction must:

- retain combined feasibility as an independent result;
- derive solar from solar-only economics and solar-specific constraints;
- derive battery finance from incremental battery evidence;
- derive backup from energy, power, reserve, degradation, recharge, and
  architecture;
- preserve separate selected-plan and full-backup budget verdicts;
- return a provisional sizing range when credible objectives differ;
- reconcile entered and tariff-derived bills;
- remove the sidebar editor; and
- expose progress for the existing correctness-first search.

It must not rewrite the working energy or billing ledgers, weaken safe pruning,
or silently relax mandatory requirements.

---

## Source: `DEFAULT_COSTS_AUDIT.md`

# Default costs audit

Audit date: 19 July 2026

## Authoritative source

The only live editable default-pricing source is
`data/default_costs.csv`, resolved from the repository root. The application,
candidate search, backup ladder, deterministic research generator, reports,
and price-impact tool use `greeninvest.services.cost_catalogue_service`.

The legacy file is preserved unchanged at
`data/default_costs_legacy_backup.csv`. Historical regression fixtures and
`legacy/calculator.py` do not participate in live V3 pricing.

## Active price paths

- Solar system: exact records, interpolation between active exact records, then
  a covering range.
- Battery: a covering range with matching chemistry.
- PV inverter and battery inverter: independent covering ranges.
- Single hybrid: one shared inverter record instead of two inverter charges.
- AC-coupled and modular hybrid: separate inverter duties plus the applicable
  architecture record.
- User quotation: only the exact selected quotation-check configuration.

There is no nearest-size rule, extrapolation, Python price curve, or partial
activation of an invalid file.

## Migrated values

All eleven legacy solar totals from 1–20 kW were preserved exactly. Active
larger-solar ranges cover 21–40, 41–60, and 61–100 kW. Active LiFePO4 battery
ranges cover 2.5–20, 25–100, and 105–200 kWh. Coverage gaps are intentional:
an unsupported size remains unpriced.

## Identity and freshness

Each valid load records the raw file SHA-256, canonical active-record SHA-256,
file metadata, active count, latest effective date, and stale count. The
default freshness threshold is 90 days. A changed file is validated completely
before activation.

---

## Source: `DEFAULT_COSTS_MIGRATION_REPORT.md`

# Default costs migration report

Migration date: 19 July 2026

`greeninvest-migrate-costs` converted the five-column legacy solar table to the
unified eighteen-column catalogue.

- Legacy records preserved: 11
- Exact solar totals altered: 0
- Initial large-solar ranges added: 3
- Initial LiFePO4 battery ranges added: 3
- PV-inverter records added: 1
- Battery-inverter records added: 1
- Single-hybrid records added: 1
- AC-coupled architecture records added: 1
- Modular-hybrid architecture records added: 1
- Total active unified records: 22

The original bytes are stored in
`data/default_costs_legacy_backup.csv`. The utility refuses to overwrite that
backup unless `--overwrite` is explicitly supplied. It validates the generated
temporary catalogue before replacing the live source, so a failed migration
preserves the original.

Normal future price updates do not use the migration utility.

---

## Source: `FINAL_PRODUCTION_INTEGRITY_DELIVERY.md`

# GreenInvest production-integrity delivery

Updated 2 August 2026. This document supersedes earlier delivery reports in the
working history.

## Production repairs included

- One authoritative `CandidateEvaluation` drives the recommendation, decisions,
  comparison roles, reports, and exports.
- Mandatory average/peak bill, budget, export, grid-import, payback, coverage,
  NPV, backup, and future-readiness requirements are hard candidate filters.
- A mandatory PKR 15,000 peak-bill limit cannot select a plan whose actual peak
  month is above that value.
- No-feasible cases contain no selected or recommended plan; the closest failing
  candidate remains diagnostic only.
- Candidate search retains compact summaries and only a small set of complete
  evaluations. The process-global full-bundle cache was removed.
- Large mandatory-backup recommendations scale battery charge/discharge power
  with capacity instead of inheriting a stale 5 kW limit.
- A battery primary plan receives an exact same-solar, no-battery counterfactual
  even when mandatory-backup filtering removed solar-only candidates from the
  normal pool.
- Solar panels are priced at arbitrary capacity using editable PKR/W. Battery,
  hybrid-inverter, and grid-tie/PV-inverter prices use editable market anchors.
- Balance-of-system and installation cost uses an independent fixed curve, so
  panel/inverter edits no longer cancel themselves.
- The pricing editor is available under Methodology & Data before calculation.
  User edits receive user-edited provenance and a new effective date.
- The financial comparison role is the highest cash-NPV candidate, and no
  bill-target role is created when no target is active.
- Saved exact plans rebuild evidence for the exact saved evaluation, use a
  neutral historical label, and do not retain the candidate universe.
- Confidence can rise above Low when evidence improves, while Low applicable
  dimensions prevent an unqualified High rating.

## Current local performance observations

| Scenario | Runtime | Peak RSS | Compact summaries | Full evaluations retained |
|---|---:|---:|---:|---:|
| Default | about 14–16 s | about 118–121 MiB | 1,272 | 13 |
| 12-hour mandatory backup | about 32 s | about 134 MiB | 3,343 | 13 |

These are local screening measurements and are not hosted performance guarantees.

## Validation performed in the available environment

- `python -m compileall`: passed.
- Focused production checks for pricing monotonicity, mandatory backup,
  counterfactual construction, financial-role selection, no-target behaviour,
  saved-plan consistency, and confidence: passed.
- Core non-UI test groups that do not require unavailable dependencies were run
  successfully.
- Direct default and heavy mandatory-backup production calculations completed.

## Validation not independently run here

Streamlit AppTest, PyArrow-dependent research scripts, Ruff, mypy, and the
four-browser Playwright matrix were not run because those pinned dependencies
and browser runtimes were unavailable in this execution environment. These
checks must be run in the project's pinned Windows environment before public
release. No browser-pass count from an earlier version is claimed for this build.

## Delivery hygiene

The clean handoff archive excludes `.git`, `.venv`, `node_modules`, generated
`outputs`, Python caches, pytest caches, and browser artifacts. Source files use
LF line endings under `.gitattributes`.

---

## Source: `LOAD_EDITOR_INTERACTION_AUDIT.md`

# Load Editor Interaction Audit

> Historical pre-fix evidence. The production editor now uses separate buffer,
> applied-draft, and calculated states; current behavior is enforced by the
> Python and four-browser regression suites.

**Date**: 2026-07-20
**Issue**: Appliance editor loses first edits and scrolls to top
**Location**: `greeninvest/pages/my_plan.py:498-656`

## Root Cause Analysis

### Current Implementation (Lines 498-656)

The appliance editor uses `st.data_editor` with the following architecture:

```python
entries = config.appliance_entries or _starter_appliances()  # Line 504
rows = pd.DataFrame([...])  # Lines 505-530
edited = st.data_editor(rows, key="draft_appliance_inventory", ...)  # Lines 531-569
```

### Identified Problems

#### Problem 1: DataFrame Rebuilt Every Rerun
**Location**: Lines 504-530

Every Streamlit rerun reconstructs the DataFrame from `config.appliance_entries`. This means:
- User edits to the data_editor are returned as `edited`
- But the next rerun rebuilds `rows` from the old `config.appliance_entries`
- The widget key `"draft_appliance_inventory"` receives fresh data each time

**Evidence**: Line 504 sources data from config, not from session state editor buffer.

#### Problem 2: Appliance IDs Based on Row Index
**Location**: Line 586

```python
appliance_id=f"appliance-{index + 1:03d}",
```

Appliance IDs are generated from DataFrame row index during parsing. This means:
- Adding a row changes subsequent IDs
- Sorting changes IDs
- Deleting a row renumbers everything below it
- IDs are NOT stable across edits

#### Problem 3: No Intermediate Editor State
**Location**: Lines 498-656

The flow is:
1. Build DataFrame from config
2. Display st.data_editor
3. Parse edited DataFrame
4. Return tuple

There is NO session state buffer for editor data between:
- Initial load → First edit
- First edit → Second edit
- Edit → Navigation away → Return

#### Problem 4: No State Preservation Across Reruns
**Location**: Line 536

```python
key="draft_appliance_inventory"
```

Streamlit's data_editor widget state is cleared when:
- The input DataFrame changes shape (rows added/removed)
- Parent component reruns
- Navigation occurs
- Any form submit or button click triggers rerun

The key alone doesn't preserve edits if the source DataFrame is rebuilt.

#### Problem 5: Direct Config Update Path Missing
**Location**: No evidence found

The parsed `appliance_entries` is returned from `_appliance_inputs()` but:
- We don't see where it updates `config.appliance_entries`
- We don't see session state preservation
- The draft config mechanism may not persist appliance edits properly

### Scroll-to-Top Issue

**Cause**: Streamlit reruns execute from top to bottom. Any rerun that occurs during editing:
- Re-executes from `main()` at line 183 of `app.py`
- Renders page from top
- Re-renders the entire My Decision page
- User loses viewport position

**Evidence**: No anchor preservation, no scroll restoration logic found.

### Why First Edits Are Lost

**Sequence**:
1. User opens detailed appliance mode
2. DataFrame built from starter appliances or empty config
3. User edits cell A (e.g., quantity)
4. `st.data_editor` widget internally tracks the edit
5. User edits cell B (e.g., running watts)
6. Something triggers a rerun (checkbox change, another field)
7. `_appliance_inputs()` re-executes
8. Line 504: `entries = config.appliance_entries or _starter_appliances()`
9. Config hasn't been updated yet, so same source data
10. Lines 505-530: Fresh DataFrame built
11. `st.data_editor` receives the fresh (unedited) DataFrame
12. Cell A and B edits are gone

### Why Duplicate Entry Required

**Sequence**:
1. User enters a value
2. Value exists only in widget state
3. User tabs to next field
4. Widget commits change
5. Rerun occurs (e.g., from checkbox)
6. DataFrame rebuilt from config (which doesn't have the change)
7. User must enter again

## Comparison to Working Editor Pattern

**Working Pattern** (used in production Streamlit apps):
```python
# Initialize once
if "appliance_editor_rows" not in st.session_state:
    st.session_state.appliance_editor_rows = initial_data()

# Display editor with session state as source
edited = st.data_editor(
    st.session_state.appliance_editor_rows,
    key="appliance_editor_widget"
)

# Update session state after each interaction
st.session_state.appliance_editor_rows = edited
```

**Current Pattern** (broken):
```python
# Rebuild every time
entries = config.appliance_entries or defaults()
rows = pd.DataFrame(entries)  # Fresh DataFrame every rerun
edited = st.data_editor(rows, key="...")  # Loses previous edits
```

## Required Changes

### 1. Three-Layer State Architecture

**Layer 1: Editor Buffer** (session state)
- `st.session_state.appliance_editor_rows`: Current DataFrame being edited
- `st.session_state.appliance_editor_initialized`: First-time flag
- Persists across reruns within the page

**Layer 2: Draft Configuration** (session state)
- `st.session_state.draft_config.appliance_entries`: Applied appliance list
- Updated only when user clicks "Apply changes" or "Calculate"
- This is what builds the editor buffer on page entry

**Layer 3: Calculated Configuration** (session state)
- `st.session_state.calculated_config`: Last successful calculation
- Updated only on successful Calculate
- Read-only, preserved for comparison

### 2. Stable Appliance IDs

Replace:
```python
appliance_id=f"appliance-{index + 1:03d}"
```

With:
```python
appliance_id=str(uuid.uuid4())  # Or existing ID if present
```

Add ID column to DataFrame, hidden but preserved.

### 3. Initialize Editor Once

```python
def _initialize_appliance_editor(config):
    if "appliance_editor_initialized" not in st.session_state:
        entries = config.appliance_entries or _starter_appliances()
        st.session_state.appliance_editor_rows = _entries_to_dataframe(entries)
        st.session_state.appliance_editor_initialized = True
```

### 4. Preserve Edits

```python
edited = st.data_editor(
    st.session_state.appliance_editor_rows,
    key="draft_appliance_inventory",
    ...
)
# Immediately persist edits back to session state
st.session_state.appliance_editor_rows = edited
```

### 5. Apply Button Pattern

```python
if st.button("Apply appliance changes"):
    # Validate
    parsed = _parse_appliance_dataframe(st.session_state.appliance_editor_rows)
    errors = validate_appliance_entries(parsed)
    if errors:
        st.error("Cannot apply: " + "; ".join(errors))
    else:
        # Update draft config atomically
        st.session_state.draft_config = replace(
            st.session_state.draft_config,
            appliance_entries=parsed
        )
        st.success("Appliance changes applied to draft")
```

### 6. Viewport Preservation

Add anchor above editor:
```python
st.markdown('<div id="appliance-editor"></div>', unsafe_allow_html=True)
```

After structural actions (add/remove row), restore viewport:
```python
st.markdown('<script>document.getElementById("appliance-editor").scrollIntoView();</script>', unsafe_allow_html=True)
```

## Testing Evidence Required

### Manual Test
1. Open My Decision
2. Select Detailed appliance analysis
3. Add appliance
4. Enter quantity once → Verify persists
5. Enter running watts once → Verify persists
6. Enter hours once → Verify persists
7. Change backup checkbox → Verify previous fields persist
8. Add second appliance
9. Return to first appliance → Verify all fields remain
10. Navigate to Compare & Details
11. Return to My Decision → Verify inventory remains
12. Click Calculate → Verify calculation uses current inventory

### Automated Test (Playwright)
```python
def test_appliance_editor_preserves_first_edits():
    page.goto(app_url)
    page.click('text=Detailed appliance analysis')
    page.click('button:has-text("Add row")')
    page.fill('input[aria-label="Installed qty"]', '5')
    page.fill('input[aria-label="Running W each"]', '100')
    page.click('input[type="checkbox"][aria-label="Backup"]')
    # Verify values persist
    assert page.input_value('input[aria-label="Installed qty"]') == '5'
    assert page.input_value('input[aria-label="Running W each"]') == '100'
```

## Summary

**Root Cause**: DataFrame rebuilt from config every rerun, discarding widget state

**Fix**: Three-layer state (editor buffer, draft, calculated) with stable IDs and explicit Apply action

**Scope**: Lines 498-656 in `my_plan.py` plus state management in `ui/state.py`

**Priority**: Release blocker - prevents detailed load input mode from being usable

---

## Source: `docs/archive/engineering-history.md`

# GreenInvest Pakistan V3 master update audit

Audit date: 19 July 2026
Scope: repository state immediately before the editable-cost-catalogue and
detailed-load upgrade
Project root: the active repository checkout
Live pricing file: `data/default_costs.csv`

Line references below describe the pre-change snapshot. They intentionally
remain historical references after implementation moves code.

## Executive finding

The working V3 decision-separation, monthly ledgers, candidate roles,
four-workspace UI, draft/calculated-state contract, backup ladder, and safe
candidate pruning are present and must be preserved.

The required upgrade is not yet present:

- `data/default_costs.csv` contains only eleven legacy solar rows and uses the
  five-column legacy schema.
- Large-solar, battery, inverter, installation, and architecture pricing still
  comes from `PlanConfig` defaults and UI-editable Python-backed fields.
- The live cost loader has no catalogue metadata, record validation, hashing,
  atomic refresh, or last-valid-catalogue behavior.
- “Detailed” electricity input currently means twelve manually entered monthly
  kWh values, not appliance analysis.
- The Battery & Backup appliance editor is a separate backup-only calculator;
  its rows do not feed the normal energy, bill, solar-sizing, sensitivity, or
  Monte Carlo models.
- Roof area and grid-connection limits still affect generation, pruning,
  mandatory constraints, preference ranking, component verdicts, and wording.
- Saved-plan metadata, exports, research outputs, and cache keys use static
  cost-version labels rather than the actual catalogue identity.

No references to `GreenInvest_Equipment_Prices.xlsx`,
`data/equipment_prices.xlsx`, a public pricing editor, or a private Streamlit
pricing-admin tab were found.

## Repository architecture

### Application and state

- `app.py:29-35` resolves the project root and defines the four workspaces.
- `app.py:47-52` caches city and legacy cost data together.
- `app.py:55-106` implements read-only sidebar navigation and result status.
- `app.py:109-137` routes My Decision, Battery & Backup, Compare & Details, and
  Methodology & Data.
- `greeninvest/ui/state.py:110-130` initializes canonical draft/calculated
  state.
- `greeninvest/ui/state.py:162-191` commits only successful explicit
  calculations.
- `greeninvest/ui/state.py:195-210` may rebuild a bundle when its static
  analysis key changes.
- `greeninvest/ui/state.py:232-281` keeps named plans only in session state.

### Core calculations

- `greeninvest/core/solar_model.py` builds the selected monthly energy,
  billing, finance, and result ledgers.
- `greeninvest/core/billing.py` separates grid purchases, export credits,
  fixed/demand/tax/surcharge components, and settlement.
- `greeninvest/core/finance.py` keeps maintenance and replacement cashflows
  outside the utility bill and calculates NPV, IRR, cash and financed metrics.
- `greeninvest/core/battery_model.py` contains dispatch-independent static
  backup checks, incremental battery finance, and LCOS.
- `greeninvest/services/candidate_service.py` generates, safely prunes, prices,
  evaluates, and ranks candidate roles.
- `greeninvest/services/scenario_service.py` stages selected-plan calculation,
  candidate search, bill reconciliation, recommendation construction, and the
  backup ladder.

### Consumer decision layer

- `greeninvest/core/models.py:103-160` defines independent decision and
  compatibility status enums.
- `greeninvest/core/models.py:600-667` defines `SolarDecision`,
  `BatteryFinancialDecision`, `BackupDecision`, `BillTargetDecision`,
  `QuoteDecision`, and `OverallConsumerDecision`.
- `greeninvest/core/decision_domains.py:83-234` builds the solar decision from
  solar-only evidence.
- `greeninvest/core/decision_domains.py:237-327` builds incremental battery
  financial value.
- `greeninvest/core/decision_domains.py:330-430` builds selected-backup
  suitability separately from full-target affordability.
- `greeninvest/core/decision_domains.py:433-511` builds bill-target and quote
  decisions.
- `greeninvest/core/decision_domains.py:514-641` aggregates one consumer
  summary without overwriting component statuses.
- `greeninvest/core/recommendations.py:788-1024` maps the independent domains
  into compatibility component cards, including separate selected-budget and
  full-backup-budget statuses.
- `greeninvest/core/recommendations.py:1094-1277` builds the V3 result.

## A. Pricing audit

### Every live read of `default_costs.csv`

- `app.py:47-52` reads `PROJECT_ROOT / "data" / "default_costs.csv"` through
  `load_cost_data`.
- `generate_scenarios.py:53-55` exposes `--cost-data`, defaulting to the same
  repository-relative CSV.
- `generate_scenarios.py:403` calls the same legacy `load_cost_data`.
- Tests load the file through `load_cost_data` in
  `tests/test_consumer_decision.py:31`,
  `tests/test_decision_separation_v3.py:32`,
  `tests/test_identifiers_and_validation.py:22`,
  `tests/test_screening_model.py:33`,
  `tests/test_services_and_reports.py:69`,
  `tests/test_v3_correctness.py:49`, and
  `tests/test_v3_interaction_and_candidates.py:43`.

### Current CSV schema and content

`data/default_costs.csv` has eleven rows and these columns:

1. `system_size_kw`
2. `total_installation_cost_pkr`
3. `installation_cost_pkr_per_kw`
4. `notes`
5. `confidence`

The exact solar totals are:

| kW | PKR |
|---:|---:|
| 1 | 150,000 |
| 2 | 250,000 |
| 3 | 350,000 |
| 4 | 400,000 |
| 5 | 550,000 |
| 6 | 650,000 |
| 7 | 850,000 |
| 8 | 900,000 |
| 10 | 1,200,000 |
| 15 | 1,400,000 |
| 20 | 1,800,000 |

`greeninvest/services/data_service.py:21-25` validates only three numeric
legacy columns. `load_cost_data` at lines 52-61 sorts the frame and attaches a
static `COST_DATA_VERSION`; it does not validate record identity, active
status, dates, ranges, overlaps, units, confidence, or component categories.

### Hard-coded live equipment and project prices

- `greeninvest/core/models.py:238` defaults the selected 5 kW solar price to
  PKR 550,000.
- `greeninvest/core/models.py:266` defaults the selected battery quote to
  PKR 375,000.
- `greeninvest/core/models.py:343` stores PKR 85,000/kW for large solar.
- `greeninvest/core/models.py:344` stores PKR 75,000/kWh for battery.
- `greeninvest/core/models.py:345-347` store battery installation,
  integration, and storage-inverter allowances.
- `greeninvest/core/models.py:348` stores PKR 35,000/kW for extra inverter
  output.
- `greeninvest/core/models.py:200-204` stores replacement and major-maintenance
  cashflow defaults; these are lifecycle assumptions rather than current
  catalogue acquisition prices, but are active monetary defaults.
- `greeninvest/services/architecture_service.py:80-87` applies hard-coded 1.10
  and 1.05 multipliers to AC-coupled and modular-hybrid architecture costs.
- `greeninvest/pages/my_plan.py:611-655` exposes large-solar, battery,
  installation, integration, storage-inverter, and inverter-per-kW values as
  public advanced inputs.
- `greeninvest/pages/my_plan.py:719-724` writes those UI values into
  `PlanConfig`.

No active Python dictionary duplicating the eleven CSV solar totals was found.
The duplication is instead distributed through `PlanConfig` defaults and
form fields.

### Current price matching and fallback rules

- `greeninvest/services/data_service.py:80-89` uses an exact solar row when
  present and otherwise applies the nearest row’s cost per kW. This is the
  current nearest-size fallback.
- `greeninvest/services/cost_service.py:53-63` uses exact solar totals.
- `greeninvest/services/cost_service.py:65-79` linearly interpolates total
  solar cost between surrounding exact rows.
- `greeninvest/services/cost_service.py:81-95` applies the Python
  `commercial_solar_cost_per_kw_pkr` for every size above the largest exact
  row, with no bounded CSV range.
- `greeninvest/services/cost_service.py:97-103` otherwise returns unpriced.
- `greeninvest/services/cost_service.py:137-157` prices every non-quoted
  battery from the Python per-kWh curve plus Python installation, integration,
  and storage-inverter allowances.
- `greeninvest/services/cost_service.py:197-225` adds architecture/inverter
  allowance after solar and battery price calculation.
- `greeninvest/services/architecture_service.py:65-91` derives architecture
  cost from Python inverter allowances and hard-coded coupling factors.

There is no separate CSV price lookup for PV inverter, battery inverter,
single hybrid, AC-coupled, or modular hybrid.

### User quotation override

- `greeninvest/services/cost_service.py:42-51` applies a selected solar
  quotation only when `selected=True`.
- `greeninvest/services/cost_service.py:126-136` applies a selected battery
  quotation only when `selected=True`.
- `greeninvest/services/candidate_service.py:369-449` calculates the exact
  selected quotation separately.
- `greeninvest/services/scenario_service.py:99-160` resets quotation mode and
  quote details before independent recommendation search.

The selected-quotation isolation introduced in V3 is working and must remain.

### Configuration hashes, caches, saved plans, exports, and research

- `greeninvest/core/identifiers.py:31-37` hashes the entire `PlanConfig`, so all
  current Python pricing fields participate indirectly.
- `greeninvest/ui/state.py:72-83` uses configuration hash plus static model,
  tariff, solar-data, cost-data, estimator, and assumption versions. It does
  not include file or active-record hashes.
- `greeninvest/ui/state.py:232-253` stores the `PlanConfig`, save timestamp,
  summary, and configuration hash only.
- `greeninvest/services/report_service.py:30-40` exports static cost-data and
  estimator versions plus the full current configuration.
- `greeninvest/services/report_service.py:63-119` exports one collapsed
  selected-price source, confidence, and basis; it has no component evidence
  or catalogue hashes.
- `greeninvest/services/report_service.py:171-223` likewise exports only one
  price source/confidence and the static estimator version.
- `greeninvest/services/research_service.py:164-190` attaches a static
  `COST_DATA_VERSION`, not the actual catalogue identity.
- `generate_scenarios.py:381` and
  `greeninvest/services/research_service.py:193-207` use that shared static
  output metadata.

### Pricing UI and confidence

- `greeninvest/pages/methodology.py:64-76` shows static cost-data version and
  row count.
- `greeninvest/pages/methodology.py:139-232` shows one primary-plan source,
  Python-backed provisional price inputs, and candidate counts.
- `greeninvest/ui/formatting.py:20-33` displays low-confidence estimates as a
  ±10% range.
- `greeninvest/core/confidence.py` collapses all equipment cost evidence into
  one dimension.

There is no atomic refresh, last-valid in-memory catalogue, catalogue
validation detail, stale-record threshold, file hash, active-record hash, or
result-staleness warning.

## B. Load-modelling audit

### Quick and monthly inputs

- `greeninvest/core/models.py:228-233` stores `estimate_mode`, twelve monthly
  kWh values, source label, annual growth percentage, and a generic
  day/evening profile label.
- `greeninvest/services/profile_service.py:15-19` converts one quick monthly
  average into a customer-type seasonal profile.
- `greeninvest/pages/my_plan.py:285-297` implements the quick average.
- `greeninvest/pages/my_plan.py:299-345` implements twelve monthly readings or
  a validated monthly CSV.
- `greeninvest/pages/my_plan.py:383-446` labels these as “Quick estimate” and
  “Detailed monthly use”; detailed mode is not appliance analysis.
- `greeninvest/core/solar_model.py:54` consumes the authoritative twelve-value
  tuple directly.
- `greeninvest/core/finance.py:199` applies one annual
  `consumption_growth_percent` multiplier to later-year benefits.

### Current appliance builder

- `greeninvest/core/models.py:883-891` defines the seven-field
  `CriticalAppliance` backup-only structure.
- `greeninvest/pages/battery_backup.py:45-147` creates a Streamlit data editor
  for running watts, surge watts, simultaneous-use percentage, backup hours,
  and mandatory status.
- `greeninvest/core/backup.py:7-34` aggregates mandatory rows into continuous
  load, continuous load plus the largest incremental surge, and maximum
  requested hours.
- The submitted result updates only `critical_load_kw`,
  `critical_surge_load_kw`, and `backup_hours_required` in the draft.
- Appliance rows are not stored in `PlanConfig`; navigation or rerun rebuilds
  the default editor.
- Appliance rows do not feed monthly consumption, solar sizing, normal
  inverter screening, billing, battery dispatch, sensitivity, Monte Carlo,
  research, reports, saved plans, or configuration hashes.

### Connected, simultaneous, future, and backup load

- There is no connected-load calculation or persisted connected-load field.
- “Simultaneous use” exists only as an appliance percentage in
  `greeninvest/core/backup.py:16-23`; there are no maximum simultaneous
  quantities or simultaneity groups.
- There is no current/future appliance separation or future-load priority.
- The only future-use behavior is the single lifecycle growth percentage in
  `greeninvest/core/finance.py:199`.
- Backup uses explicit `critical_load_kw` and `critical_surge_load_kw`
  (`greeninvest/services/candidate_service.py:270-316`), which is correctly
  separate from monthly kWh, but the main form still asks for these as manual
  aggregate answers.
- `greeninvest/services/backup_ladder_service.py` correctly varies only the
  critical load across 2/4/6/8/10/12-hour alternatives.

### Current load-profile performance

The monthly consumption tuple is built once per configuration, but every
candidate reruns the monthly solar, dispatch, billing, finance, backup, and
confidence calculations. There is no appliance schedule yet, so no appliance
calculation currently occurs in candidate loops.

## C. Decision-logic audit

The independent V3 domain structures are present and logically correct:

- solar economics and sizing do not derive from combined feasibility;
- battery financial value is incremental;
- selected backup suitability is independent;
- selected budget and full-backup budget are separate;
- bill targets and quotations are separate;
- combined-plan absence remains an explicit result.

Remaining issues for this upgrade:

- `greeninvest/core/decision_domains.py:101-137` can still produce Solar = NO
  from mandatory roof or grid-connection failure.
- `greeninvest/core/decision_domains.py:186-192`, `558`, and `613` place roof
  confirmation inside active consumer actions/conditions.
- `greeninvest/core/recommendations.py:852-975` still emits a Roof component.
- `greeninvest/core/recommendations.py:1084` and `1479-1488` still treat roof
  as decision/risk evidence.
- Price confidence is one collapsed candidate field
  (`greeninvest/core/models.py:748-761`) rather than separate solar, battery,
  PV-inverter, battery-inverter, architecture, and installation evidence.
- There is no structured `DecisionEvidence` trace for every component.

## D. Scope audit

### Active roof eligibility

- `greeninvest/pages/my_plan.py:399-439` collects usable roof area.
- `greeninvest/core/models.py:261-262` and `294` store roof values and priority.
- `greeninvest/core/validation.py:392-406` warns when the selected proposal
  exceeds a derived roof limit.
- `greeninvest/core/constraints.py:21-28` derives roof capacity.
- `greeninvest/core/constraints.py:49`, `87-90`, `164`, and `232-236` put roof
  in constraints and requirement summaries.
- `greeninvest/services/candidate_service.py:177-182` adds a roof-size
  neighborhood.
- `greeninvest/services/candidate_service.py:452-472` prunes candidates for a
  mandatory roof limit.
- `greeninvest/services/candidate_service.py:835-870` rewards passing a roof
  preference.
- `greeninvest/services/candidate_service.py:1063-1097` reports a
  roof-constrained size.
- `greeninvest/core/bill_targets.py:164-188` reports target roof area.
- Roof wording remains in confidence, reports, methodology, current docs, and
  tests.

### Active connection eligibility

- `greeninvest/core/models.py:310` stores `grid_connection_limit_kw`.
- `greeninvest/core/constraints.py:51-54` calculates a connection-limit pass.
- `greeninvest/core/constraints.py:127-131` makes a positive entered connection
  limit mandatory.
- `greeninvest/services/candidate_service.py:183-187` adds a connection-size
  neighborhood.
- `greeninvest/services/candidate_service.py:468-471` prunes above the
  connection limit.
- `greeninvest/services/candidate_service.py:1107-1110` reports the
  connection-constrained size.
- `greeninvest/core/decision_domains.py:109-113` can produce a solar-specific
  failure from it.

No active meter-compatibility, sanctioned-load, or utility-approval fields
were found. Historical audit/doc references exist and must be updated or
clearly marked historical. The required final disclaimer must be the only
consumer-facing treatment of site, utility, protection, compatibility, and
installation approval.

## E. Performance audit

Current measured baseline in `docs/performance.md`:

| Case | Time | Generated | Safely pruned | Evaluated |
|---|---:|---:|---:|---:|
| Default | median 1.316 s | 34,344 | 34,143 | 201 |
| Rawalpindi 12-hour backup | 14.007 s | 42,224 | 39,687 | 2,537 |

Current stages in `greeninvest/services/scenario_service.py` do not yet include
“Building your electricity-use profile” or “Loading current default costs.”

Current repeated work:

- `greeninvest/services/candidate_service.py:642-727` loops through candidate
  triples and calls full selected-plan calculation for every survivor.
- `greeninvest/services/candidate_service.py:522-591` performs monthly solar,
  dispatch, backup, and battery-price work while proving battery dominance.
- `greeninvest/core/solar_model.py` rebuilds monthly solar/dispatch/billing and
  lifecycle finance for each candidate.
- `greeninvest/services/cost_service.py` rescans/sorts legacy solar rows per
  lookup (`_catalogue_rows`, lines 25-32).
- There is no reusable exact/interpolated/range lookup index.
- There is no normalized quick/detailed profile object to reuse.
- Discount factors and tariff baselines are recalculated within plan
  calculations.

The safe-pruned/exhaustive equivalence contract exists in
`tests/test_v3_interaction_and_candidates.py:253-322` and must remain.

## F. Monte Carlo audit

### Location and execution

- The feature is optional under Compare & Details → Advanced
  (`app.py:120-130`, `greeninvest/pages/advanced.py:44-95`).
- It runs only when the button is pressed
  (`greeninvest/pages/advanced.py:145-159`).
- State cache identity is only the configuration hash
  (`greeninvest/pages/advanced.py:46`, `153-158`), not catalogue identity.

### Variables and distributions

`greeninvest/services/simulation_service.py:29-123` documents and
`143-152` samples:

- solar resource: triangular 0.90 / 1.00 / 1.10;
- correlated shading/availability outlook: triangular -2 / 0 / 6 percentage
  points;
- annual consumption: triangular 0.90 / 1.00 / 1.15;
- shared tariff level/escalation outlook: triangular 0.80 / 1.00 / 1.30;
- export value: triangular 0 / 1.00 / 1.20;
- installation overrun: triangular 1.00 / 1.03 / 1.15;
- shared battery/replacement cost: triangular 0.80 / 1.00 / 1.30;
- battery degradation: triangular 0.70 / 1.00 / 1.50;
- replacement timing: discrete integer shift -2 through +2;
- finance rate: triangular 0.80 / 1.00 / 1.25.

Detailed appliance hours, seasonal duration, time-of-use shares, future loads,
critical-load multipliers, and monthly-use variation are not sampled because
the detailed model does not exist.

### Seed, failures, and outputs

- `greeninvest/services/simulation_service.py:132-137` uses an explicit seed
  or derives one from the configuration hash.
- Lines 215-255 retain supported failed runs and their error text.
- Lines 257-289 return requested, valid, failed, seed, positive-NPV frequency,
  standard error, interval, convergence label, runs, and sampled inputs.
- `greeninvest/pages/advanced.py:221-239` derives downside/median/upside NPV.
- The result does not yet return payback probability, downside/median/upside
  bill, principal drivers, or detailed-load uncertainty.
- The UI describes the result as a screening frequency rather than a
  prediction.

## Data, tests, and documentation baseline

- `data/city_pvout.csv`: 121 city rows.
- `data/default_costs.csv`: 11 legacy solar price rows.
- `data/assumptions.csv`: 12 assumption rows.
- `data/sources_log.csv`: 4 source rows.
- Python suite: 177 passing tests before this upgrade.
- Browser suite: 20 passing cases across Chromium, Edge, Firefox, and WebKit.
- Browser configuration already has `reuseExistingServer: false`.
- Compare & Details currently limits consumer alternatives to three
  (`greeninvest/pages/compare.py:44-110`).
- Main-page selected-plan evidence and explicit progress behavior are already
  covered by the V3 tests and must not regress.

## Controlled implementation conclusions

1. Replace the legacy `load_cost_data` path with one immutable validated
   catalogue service and keep compatibility only at explicit boundaries.
2. Migrate the existing eleven totals exactly before changing live pricing.
3. Remove live component-price defaults and pricing form fields; quote inputs
   remain user-owned.
4. Carry component `PriceEvidence` and catalogue identity through candidates,
   decisions, caches, reports, saved plans, research, sensitivity, and Monte
   Carlo.
5. Add one normalized `LoadProfileSummary` built once per calculation.
6. Preserve quick-mode drafts while adding persistent appliance/future/backup
   drafts for detailed mode.
7. Remove roof and connection fields from active eligibility, pruning,
   ranking, component verdicts, and the main form while retaining legacy import
   compatibility fields as inert metadata.
8. Keep energy/backup evidence when prices are unavailable, but exclude
   unpriced candidates from financial and combined financial ranking.
9. Preserve all working V3 decision separation and safe-pruning contracts.

---

## Source: `docs/archive/engineering-history.md`

# Pricing Impact Report

Generated: 19 July 2026

`greeninvest-pricing-impact` compared the active default catalogue with the
controlled edited fixture in `tests/fixtures/default_costs_edited.csv`. The
fixture raises all solar entries by 5% and all battery entries by 15%, while
leaving inverter and architecture records unchanged.

Both catalogues validated before calculation. The same three fixed scenarios in
`tests/fixtures/pricing_impact_scenarios.csv` were evaluated under each file.
Neither input catalogue was modified.

## Result

| Fixture | Selected cost change | NPV change | Simple payback, old → new | Verdict changed | Recommended range changed |
|---|---:|---:|---|---|---|
| Household, Lahore | +7.56% | −PKR 117,389 | 4.58 → 4.91 years | No | No |
| Backup, Rawalpindi/Islamabad | +6.22% | −PKR 150,403 | 4.16 → 4.40 years | No | No |
| Office, Karachi | +4.59% | −PKR 203,638 | 2.96 → 3.09 years | No | No |

All three fixtures passed. None became unpriced. Pricing confidence remained
Low because each selected plan used at least one low-confidence catalogue range.
The 5% alert threshold flagged the Lahore and Rawalpindi/Islamabad selected-cost
changes.

The complete machine-readable evidence is
`outputs/pricing_impact_v3.csv`. It includes:

- both raw-file and normalized active-record SHA-256 identities;
- selected project cost;
- best financial and backup-compliant configurations;
- recommended solar range;
- battery-financial and combined-feasibility status;
- NPV, IRR, simple and discounted payback;
- annual post-solar bill;
- pricing confidence and pricing methods; and
- flags for material cost, verdict, size, stale-record, newly-unpriced, and
  fixture-failure changes.

## Reproduce

```powershell
.\.venv\Scripts\greeninvest-pricing-impact `
  --old data\default_costs.csv `
  --new tests\fixtures\default_costs_edited.csv `
  --fixtures tests\fixtures\pricing_impact_scenarios.csv `
  --output outputs\pricing_impact_v3.csv `
  --cost-change-threshold-percent 5 `
  --overwrite
```

The tool exits before scenario comparison when either catalogue is invalid and
refuses to replace an existing output unless `--overwrite` is supplied.

---

## Source: `UX_AND_INTERACTION_AUDIT.md`

# GreenInvest Pakistan V3 UX and interaction audit

Audit date: 2026-07-18
Scope: completed correctness-first consumer redesign

## Outcome

The consumer workflow now starts with one canonical My Decision input surface.
Inputs write to a draft configuration; every result page continues to read the
last successfully calculated configuration. Navigation, uploads, saved-plan
loading, restore, and reset no longer calculate implicitly.

The corrected V3 energy, billing, finance, backup, requirement, and
recommendation contracts remain in place. `calculator.py` and the isolated
legacy calculator were not changed.

The product is now four workspaces rather than seven equally prominent pages:
My Decision, Battery & Backup, Compare & Details, and Methodology & Data.
Options, bills, risks, and advanced analyses are dedicated tabs within
Compare & Details. My Decision shows only the calculated consumer plan and one
overall verdict before secondary evidence.

## Reproduced root causes

| Symptom | Reproduced cause | Correction |
|---|---|---|
| Opening the form immediately showed “unsaved” | The Edit button assigned a manual boolean before a field changed | Removed edit mode; unsaved state is derived from normalized draft and calculated hashes |
| Reverting a number could still look changed | Integer and equivalent float values serialized differently in the hash | Numeric normalization treats equivalent integer-valued floats identically |
| Results changed outside Calculate | `ensure_analysis()` followed the mutable `plan_config` and rebuilt on a hash mismatch | Analysis reads `last_calculated_config`; only Calculate commits a draft |
| Sidebar behaved like a competing editor | Restore, Reset, Edit, status, and a prominent configuration hash were mixed into navigation | Navigation and status are read-only; all inputs live in the single My Decision form; destructive controls remain on My Decision; identifiers moved to technical details |
| Inputs were below a long result page | `_result_overview()` rendered before `_input_form()` | Essentials are the first content below a 96–132 px compact header |
| Battery controls required an extra calculation | Visibility used the previously calculated battery purpose | Conditional controls use the current draft widget value in the same rerun |
| Dropdowns were reported displaced | The UI had scroll-heavy content, transformed hover cards, and no portal regression coverage | Removed visual transforms, retained browser-managed placement, raised portal stacking only, and added geometry assertions |
| Large plans stopped at the price catalogue | Candidate generation and price lookup were coupled | Physical candidates extend to 100 kW and custom storage above 100 kWh; pricing is a separate versioned interface |
| Above-catalogue prices could be implicit | Nearest cost-per-kW behavior silently extended catalogue economics | Every price is labelled quotation, exact reference, interpolation, commercial estimate, or unpriced |
| Research generation imported Streamlit | Defaults and seasonal profiles lived in `ui.state` | Moved both to `services.profile_service`; research code has no UI import |

## Draft and calculation contract

- `draft_config` is the only editable configuration.
- `last_calculated_config` is the configuration used by all result pages.
- `plan_config` remains a compatibility alias for the calculated configuration.
- Unsaved state is `configuration_hash(draft) != configuration_hash(calculated)`.
- Open: no unsaved state.
- Change: changed field names are shown.
- Revert: unsaved state clears.
- Calculate: validates, builds, commits, timestamps, and invalidates only
  secondary analysis tied to the old calculated configuration.
- Restore: discards the draft; more than one changed field requires confirmation.
- Reset: changes the draft only and requires confirmation.
- Page navigation preserves both draft and calculated results without rebuilding.
- Loading a saved plan creates a draft; it does not replace results.

The analysis cache key includes configuration, model, tariff, solar-resource,
cost-data, cost-estimation, and assumption-set versions.

## Candidate and pricing correction

Generated solar candidates include:

- every reference-catalogue size;
- every 2 kW from 20 through 100 kW;
- the selected size; and
- load-match floor, ceiling, below, above, and rounded values.

Generated storage candidates include:

- 0, 2.5, 5, 7.5, 10, and 12.5 kWh;
- every 5 kWh from 15 through 100 kWh;
- selected and required-capacity neighborhoods; and
- custom commercial sizes above 100 kWh when required, including the
  130/132.5/135 kWh neighborhood for the reproduced 131.1 kWh requirement.

Generated inverter candidates include 1, 2, 3, 4, and every whole kW through
100 kW, plus selected, minimum continuous, minimum surge-compatible, and one
practical size-above neighborhoods.
The inverter set is generated independently of solar capacity.

The candidate funnel is explicit:

1. Generate the complete auditable search space.
2. Remove only physically impossible, mandatory-limit, unpriced-for-finance,
   or mathematically dominated candidates.
3. Price remaining candidates through the versioned cost service.
4. Retain the least-cost conflict evidence needed to explain mandatory budget
   and backup incompatibilities.
5. Run full energy, billing, finance, backup, and requirement evaluation.
6. Exclude unpriced candidates from financial and combined ranking.

A controlled-grid regression test proves the safe-pruned and exhaustive modes
return the same winner and recommendation roles. There is no
“decision-relevant neighbourhood” heuristic.

## Interaction and responsive verification

The Playwright suite starts a clean Streamlit server and runs the same five
checks in Chromium, Microsoft Edge, Firefox, and WebKit:

- initial My Decision inputs and no false unsaved warning;
- change, revert, navigation, and Calculate behavior;
- dropdown geometry in a column at normal scale;
- dropdown geometry after scrolling to an expander;
- dropdown geometry with the sidebar state changed;
- actual browser zoom at 80%, 100%, and 125%;
- 390 × 844 mobile layout and horizontal overflow;
- every dedicated functional tab; and
- browser console errors.

Result: **20/20 Playwright tests passed**. The geometry assertion permits at most
3 px horizontal displacement and at most 12 px between the control and the
nearest dropdown edge.

The Python suite includes AppTest coverage for the same draft contract plus
candidate, pricing, CSV, generator, ledger, billing, backup, recommendation,
confidence, and legacy regression coverage. Final result: **146/146 tests
passed**.

## Accessibility and visual treatment

- White surfaces, dark ink, and deep green/teal accents retain high contrast.
- Status always includes text; color is supplementary.
- Focus rings are visible.
- Popovers use white surfaces, dark text, a visible border, and a selected-row
  state.
- Charts are line or bar based. The comparison chart is a grouped cost/NPV bar
  chart rather than a bubble scatter.
- Main results contain one plan, one verdict, six metrics, individual consumer
  checks, and next actions. Alternatives, ledgers, candidate counts, price
  evidence, and lifecycle details are in secondary workspaces or collapsed
  technical sections.
- Dataframe headings are consumer labels with units; backend field names are
  not exposed on My Decision.

## Post-change performance evidence

The complete measurements, candidate funnels, test timings, and scaling notes
are in [`docs/performance.md`](../performance.md). On this workstation,
the default plan’s median calculation time was **2.1803 seconds** across five
runs. The deliberately difficult Rawalpindi/Islamabad case generated 42,224
combinations, safely removed 39,701, fully evaluated 2,523, and completed in
**14.5531 seconds**. Correctness is retained even when that search is slower.

## Visual evidence

- Before redesign: `docs/screenshots/baseline/`
- After redesign: `docs/screenshots/after/`
- Input-first desktop: `docs/screenshots/after/01-my-decision-inputs.png`
- Verdict-first result: `docs/screenshots/after/02-my-decision-result.png`
- Consumer comparison chart: `docs/screenshots/after/04-compare-details.png`
- Dropdown at 125% browser zoom:
  `docs/screenshots/after/06-dropdown-125-percent.png`
- 390 px mobile: `docs/screenshots/after/07-mobile-390.png`

## Remaining limitations

- Monthly resolution is not hourly dispatch or an engineering design.
- Saved plans are session-only.
- Commercial cost curves are low-confidence estimates, not quotations.
- Tariff defaults are illustrative until replaced with bill-specific values.
- Browser zoom behavior outside the tested engines can still vary by operating
  system and browser version; the app avoids fixed popover offsets and
  transformed root containers so native placement remains the source of truth.

---

## Source: `V3_RESULTS.md`

# V3 decision-separation result

Reviewed: 18 July 2026

## Exact Rawalpindi/Islamabad case

Inputs:

- 4,520 kWh/month
- selected 20 kW solar at PKR 1,800,000
- selected 30 kWh battery at PKR 2,000,000
- 5.9 kW critical continuous / 7.0 kW surge load
- mandatory 12-hour backup
- selected 20 kW continuous / 30 kW surge inverter
- mandatory PKR 5,000,000 budget
- PKR 55/kWh import and PKR 11/kWh export
- entered actual bill PKR 33,000/month

## Before correction

The energy, bill, finance, and backup ledgers were already internally useful,
but decision aggregation produced:

| Decision | Contaminated result |
|---|---|
| Combined plan | None |
| Overall | `NO FEASIBLE PLAN` |
| Solar installation | `NO` |
| Solar size | `UNCERTAIN` |
| Battery for financial savings | `NOT ENOUGH INFORMATION` |
| Selected battery for backup | `NO` |
| Recommended action | Increase budget or revise requirements |

The incorrect path is documented in
[`DECISION_INTERPRETATION_AUDIT.md`](engineering-history.md).
`combined_plan is None` was passed into `_individual_verdicts()`, which returned
solar `NO` before inspecting solar-only economics.

## After correction

| Decision | Corrected result |
|---|---|
| Overall consumer summary | `YES, WITH CONDITIONS` |
| Headline | Install solar, but full 12-hour backup is outside the current budget |
| Solar installation | `YES, WITH CONDITIONS` |
| Provisional solar range | 42.1–58 kW |
| Selected 20 kW solar | Too small for annual-energy matching, but financially positive |
| Battery for savings | `MARGINAL` from the actual incremental calculation |
| Selected 30 kWh battery for backup | `NO` — approximately 2.7458 hours |
| Required nominal battery | 131.1111 kWh |
| Practical full-target battery | 132.5 kWh |
| Selected quotation budget | `PASS` |
| Full-backup budget | `FAIL` |
| Combined feasibility | `NO` / `NO_FULLY_COMPLIANT_PLAN` |
| Quote | Incomplete until scope, protections, taxes, and warranties are supplied |
| Financial confidence | Low |

Recommended action:

> Proceed with solar after obtaining verified quotations in the provisional
> 42.1–58 kW range. Do not treat the selected battery as a full backup
> solution. Reduce backup duration or critical load, phase storage, or increase
> the budget.

The quotation action explicitly requests 42, 46, 50, 54, and 58 kW itemised
proposals and a roof confirmation.

## Preserved selected-plan evidence

| Measure | Value |
|---|---:|
| Selected project cost | PKR 3,800,000 |
| Cash NPV | PKR 7,114,391.01 |
| Simple payback | 3.1081 years |
| Model bill before solar | PKR 248,600/month |
| Model bill after solar | PKR 149,412.01/month |
| Remaining grid purchases | 33,484.1541 kWh/year |
| Selected backup duration | 2.7458 hours |

These values still describe the exact user-entered 20 kW + 30 kWh proposal.
The main page shows this selected plan only; alternative scenario detail stays
in secondary workspaces.

## Independent comparison roles

| Role | Configuration | Provisional cost | Result |
|---|---|---:|---|
| Annual-energy match | About 42.1 kW solar | Range required | Sizing anchor |
| Best provisional financial estimate | 58 kW solar only, about 47 kW PV inverter | PKR 4,930,000 base assumption | Strong positive NPV; low-confidence commercial price |
| Least-cost backup-compliant estimate | 42 kW PV, 132.5 kWh storage, 34 kW PV inverter, 8/12 kW battery inverter | PKR 13,787,500 base assumption | Meets backup; exceeds budget by PKR 8,787,500 |
| Combined plan | None | — | No candidate meets every mandatory requirement |

The backup inverter is no longer forced to the PV inverter rating. At the
screening allowance, 8 kW continuous / 12 kW surge is selected for the 5.9 kW
critical circuit, while the PV inverter remains about 34 kW.

## Bill reconstruction

| Baseline | Amount |
|---|---:|
| Actual bill entered | PKR 33,000/month |
| Model-reconstructed bill | PKR 248,600/month |
| Difference | PKR -215,600/month |
| Difference as share of entered bill | -653.3% |

The absolute gap exceeds the 10% threshold. The app warns that fixed charges,
taxes, time-of-use rates, demand charges, or consumption data must be reviewed,
and solar financial confidence remains low.

## Backup choices

The result now generates 2, 4, 6, 8, 10, and 12-hour choices for the current
5.9 kW critical load and reduced 4, 3, and 2 kW circuits. For 12 hours:

| Critical load | Nominal battery | Battery inverter | Base project estimate |
|---:|---:|---:|---:|
| 5.9 kW | 132.5 kWh | 7.5 kW | PKR 15,130,000 |
| 4.0 kW | 90.0 kWh | 5.0 kW | PKR 11,855,000 |
| 3.0 kW | 67.5 kWh | 4.0 kW | PKR 10,132,500 |
| 2.0 kW | 45.0 kWh | 3.0 kW | PKR 8,410,000 |

The UI displays low-confidence costs as ranges rather than these base-assumption
point values.

## Root causes corrected

1. Combined feasibility no longer supplies the solar verdict.
2. Battery financial value uses incremental cashflows even when backup is
   infeasible.
3. The optimizer seed no longer retains quotation-check mode and therefore
   cannot make a generated large inverter appear included in a user quote.
4. PV and battery inverter duties and costs are separate.
5. The selected quotation and full-backup budget receive separate statuses.
6. Actual and reconstructed bills are both retained.
7. Missing bill targets become `NOT APPLICABLE` only for the bill-target domain.
8. Above-catalogue financial winners use provisional language and cost ranges.
9. The sidebar contains no second editing surface.
10. Long searches report consumer-facing stages, elapsed time, and candidate
    count.

## Candidate accounting

| Stage | Count |
|---|---:|
| Solar sizes generated | 52 |
| Battery sizes generated | 28 |
| Inverter sizes generated | 29 |
| Cartesian combinations generated | 42,224 |
| Safely pruned | 39,687 |
| Fully evaluated | 2,537 |
| Fully compliant | 0 |

The expanded result is verified by the 31 acceptance tests in
`tests/test_decision_separation_v3.py` in addition to the existing ledger,
candidate, state, reporting, and browser suites.
