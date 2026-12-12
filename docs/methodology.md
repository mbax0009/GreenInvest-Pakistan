# Screening methodology

GreenInvest v4 is a public web application backed by the independently
versioned `3.1.4-screening` calculation contract. It models twelve months and
returns the main answer first, followed by battery and backup, bills and energy,
and downloadable evidence. Every result includes the selected inputs, source
labels, versions, decision rules, loss assumptions, confidence, and limitations.

The calculation order is:

1. Build one authoritative load profile. Quick mode expands average monthly
   use; detailed mode derives current energy, connected/simultaneous/startup
   power, future demand, and explicit backup load from the appliance inventory.
2. Atomically validate the unified cost catalogue and retain its raw-file and
   active-record identities.
3. Validate the remaining physical and financial inputs.
4. Convert city raw PVOUT to delivered AC yield using multiplicative losses.
5. Reconcile monthly generation, direct solar, battery input/delivery/loss,
   export, curtailment, grid purchases, and outage-unserved energy.
6. Price the monthly baseline and post-solar bills under the selected tariff
   and export-settlement rules.
7. Build joint solar, battery, and inverter candidates independently of price.
   Household searches retain dense small-system coverage. Commercial and
   industrial searches use procurement-scale anchors plus compact neighbourhoods
   around load match, bill target, connected load, backup energy and site limits.
8. Price every component by exact row, interpolation, matching range, or a
   disclosed boundary curve. Large-project reference anchors apply restrained
   volume savings rather than a single unlimited cost-per-unit assumption.
9. Calculate backup energy, continuous power, surge, discharge, state-of-charge
   cases, degradation, and weak-month recharge.
10. Evaluate mandatory, preferred, and informational requirements. Entered
    roof area uses a disclosed 5.5 m²/kW screening allowance; panel layout,
    shading, structure, safety, and utility feasibility remain outside scope.
11. Exclude mandatory failures and unpriced financial candidates before
    objective ranking.
12. Return selected, financial, backup-compliant, combined, and future-ready
    plan roles.
13. Apply lifecycle degradation, operating costs, replacements, residual
    value, financing, NPV, IRR, and payback.
14. Build component decision evidence and assess confidence separately from
    profitability.

The published large-project screening envelope is 4 MW solar, 100 MWh nominal
storage and 6 MW continuous battery-inverter capacity. These are screening
limits, not an engineering or procurement guarantee. Projects above them need a
project-specific electrical design, interval load data and supplier quotations.

The underlying v3 physical and financial identities retained by v4 are documented in
[`v3_decision_and_ledgers.md`](v3_decision_and_ledgers.md).

Generated plans select compatible inverter models from the dated price snapshot,
using actual whole-unit capacities and prices (7 kWp selects 8 kW AC). Unmatched
capacities use an explicitly labelled price extrapolation. Shared hybrids also
cover the selected backup power requirement. This conservative product policy
avoids automatic DC oversizing without a verified equipment design; exact
installer quotes retain their stated capacities and flag smaller AC ratings
for review.
Battery-inverter sizing is a separate continuous-load/surge check. See
[inverter sizing and verification boundaries](inverter-sizing.md).

Final site suitability, utility approval, protection design, equipment
compatibility, and installation must be confirmed by a qualified installer and
the relevant utility.
