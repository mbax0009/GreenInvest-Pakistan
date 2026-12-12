# Consumer decision contract

## Product answer

Every successful v4 API calculation runs the `3.1.4-screening` model contract
and creates an `OverallConsumerDecision` containing five independent domain results:

1. `SolarDecision`
2. `BatteryFinancialDecision`
3. `BackupDecision`
4. `BillTargetDecision`
5. `QuoteDecision`

The compatibility `DecisionResult` contains this object as `consumer_decision`
for existing pages and reports. Combined-plan eligibility is not an input to
the solar or battery-financial verdict.

Allowed component statuses are `YES`, `YES, WITH CONDITIONS`, `MAYBE`,
`MARGINAL`, `PARTIAL`, `NO`, `NOT ENOUGH INFORMATION`, and `NOT APPLICABLE`.
Allowed overall statuses are `YES`, `YES, WITH CONDITIONS`, `MAYBE`, `NO`,
`NO FEASIBLE COMBINED PLAN`, and `NOT ENOUGH INFORMATION`.

## Overall hierarchy

- `YES`: solar is worthwhile, relevant mandatory requirements for the proposed
  action pass, and no material condition remains.
- `YES, WITH CONDITIONS`: solar is worthwhile but a material condition remains,
  including unverified price, tariff evidence, quotation revision, or
  unaffordable full backup.
- `MAYBE`: solar value or evidence is sensitive.
- `NO`: the solar investment itself is unsuitable or not worthwhile.
- `NO FEASIBLE COMBINED PLAN`: solar may remain worthwhile, but no single
  candidate satisfies every mandatory combined requirement.
- `NOT ENOUGH INFORMATION`: essential solar-decision evidence is genuinely
  absent.

A missing mandatory-compliant plan remains terminal. A strong screening
result can carry low evidence confidence when those limitations reflect
common monthly or regional input assumptions. Confidence remains visible.
For a low-confidence case, a 20% increase in upfront cost must leave positive
cash NPV for both solar and the primary plan. This one-factor stress check
follows the storage downside convention. It does not forecast prices or
replace a quotation.

A supported market rate or interpolation alone does not trigger a condition.
An extrapolation, provisional range, weak cost evidence, missed backup target,
missed budget or roof preference, or material bill mismatch still does.
The web calculator starts with the current bill blank. Without a comparison
bill, the estimate uses units and tariff and skips bill reconciliation.
Percentage reduction targets need a positive bill baseline.

The impact dashboard counts historical outcomes without rewriting earlier
decisions. Its three stored groups combine conditional, uncertain and
incomplete assessments under **Needs review**.

## Domain rules

### Solar

Solar uses solar-only NPV, payback, bill reduction, remaining grid purchases,
bill target, budget, pricing confidence, and sensitivity. Battery energy,
battery power, recharge, and backup budget failures cannot create solar `NO`.
Entered roof area can constrain candidate size through the disclosed area
allowance. Roof geometry, shading, structure, layout, safety, and grid-connection
feasibility remain outside the model and require external confirmation.

When annual-energy match and provisional financial sizing materially differ,
the result returns `recommended_range_kw`. Low-confidence range prices cannot
become an unqualified precise recommendation. An unpriced plan retains its
energy evidence but is excluded from financial ranking.

### Battery financial

Battery financial status uses the same solar size with and without storage and
reports incremental installed cost, NPV, NPV ratio, IRR, discounted payback,
break-even installed price, a 20% price downside, and sensitivity. A small
positive result is `MARGINAL`. Available incremental data cannot return
`NOT ENOUGH INFORMATION`.

### Backup

Backup uses battery energy, continuous output, surge output, battery discharge
power, reserve, degradation, and recharge. It reports selected achievable
hours and the nominal capacity needed for the target. Backup status is
independent of battery financial status.

PV inverter, battery inverter, and backup-circuit duties are separate fields.
The model supports single-hybrid, separate PV and battery inverters,
AC-coupled storage, and modular hybrid architectures. Every priced architecture
component comes from the same catalogue and is included once in cashflow.
Recommendations assume the selected architecture and do not compare architecture
alternatives; an architecture shown in the result is therefore an assumption,
not the winner of an architecture optimization.

### Bill target and bill reconstruction

Bill-target status compares only the active post-solar bill target with the
relevant plan. With no target it is `NOT APPLICABLE`.

The calculation also retains:

- `actual_bill_entered_pkr`
- `model_reconstructed_bill_pkr`
- `bill_reconstruction_gap_pkr`
- `bill_reconstruction_gap_percent`

An absolute gap above the configurable threshold (10% by default) displays a
warning and sets financial confidence to low.

### Quotation

Quotation status checks the entered proposal only. A quotation can be
incomplete or require comparison while solar remains worthwhile. A user
quotation overrides default prices only for the exact selected proposal.
Exact catalogue rows, interpolations, matching ranges, and unpriced candidates
remain distinguishable. Included components and optional scope line items are
counted once.

## Load authority

Quick mode uses the entered average monthly electricity use and a disclosed
seasonal profile. Detailed mode uses one appliance inventory as the
authoritative current-load source. It derives connected demand, simultaneous
demand, startup surge, seasonal energy, and time-of-use mix.

Future-use rows remain separate from current savings and produce a future-ready
size and start-year explanation. Only rows explicitly included in backup enter
the backup load. Draft appliance edits do not affect the calculated result
until **Calculate my decision** succeeds.

## Plan roles and display contract

The engine retains selected, financial, backup-compliant, and combined plan
roles. The My Decision metrics and charts show only the consumer's selected
configuration. Provisional sizing alternatives are summarized as a range and
action; detailed scenario data remains in secondary workspaces.

The overall verdict and main action render before metrics and advanced sections.
The v4 result then separates **Why this answer**, **Battery & backup**, **Bills &
energy**, and **Evidence & downloads**. The left rail is navigation only: it
expands on hover or keyboard focus on desktop and becomes a drawer on mobile.
Editable inputs remain in the guided calculator, not in navigation.

## Calculation state and progress

Draft inputs remain separate from the last successful result. Only **Calculate
my decision** validates and replaces the calculated bundle. Long searches show:

1. Preparing calculation data
2. Building electricity-use profile
3. Loading current default costs
4. Validating your information
5. Calculating your current plan and checking solar sizes
6. Checking battery and inverter options
7. Testing bill, budget, roof, and backup requirements
8. Ranking viable choices and building the recommendation

Elapsed time and the live engine stage are visible without an invented
percentage or finish-time estimate. Repeated identical requests can return from
the bounded recent-result cache. After completion, the page opens the calculated
result and preserves an editable browser draft.
