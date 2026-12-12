# Inverter capacity screening

Reviewed 18 October 2026. Model `3.1.3-screening`.

## Different duties and units

- Solar array: panel nameplate **kWp DC**, not constant delivered AC power.
- PV inverter: rated solar conversion **kW AC**.
- Battery inverter: continuous and duration-dependent surge **kW** for protected loads.
- Battery capacity: **kWh** of stored energy, not discharge power.

A 7 kWp DC array with a 6 kW AC PV inverter has a ratio of 7/6 = 1.17.
That can be valid for a specific verified model and string design, but is no
longer an automatic GreenInvest recommendation. Automatic selection now uses an
8 kW AC inverter for 7 kWp DC. A quote containing 6 kW is preserved and flagged
for review. Battery capacity alone does not establish available backup power.

## Generated recommendations

`greeninvest/core/inverter_catalogue.py` selects from the eligible PV or hybrid
listings in the dated `data/market_prices.json` snapshot. It uses the correct
inverter class and excludes explicitly incompatible household connection phases,
off-grid equipment, charge controllers and simulated/modified/square-wave output.
Explicit output kW/W is read from the product name. kVA, PV-input and model
numbers are not treated as AC kW; ambiguous listings are excluded. An unspecified
phase is an outstanding datasheet check, not verified compatibility.

The automatic DC/AC ceiling remains **1.0**: 5 kWp selects a listed 5 kW unit,
7 kWp selects 8 kW and 42 kWp selects 50 kW. Hybrid capacities such as 6.6, 8.5
and 9.2 kW are retained when present; no generic standard-size ladder is used.
This conservative product policy does not establish manufacturer limits.

The optimizer samples catalogue capacities geometrically and retains the exact
entered and protected/future-load power boundaries, keeping lifecycle search
bounded. Each resulting duty still selects from all compatible listings;
the search anchors do not restrict the model selector's available capacities.

At the smallest adequate listed capacity, market-average mode chooses the real
model nearest the source-balanced mean unit price. Price bands choose an actual
model at the requested price quantile. Both charge whole listed units at their
listed prices. A component selection pins that model; manual rates and the
editable legacy reference catalogue remain explicit price overrides.

An automatic selection may exceed the duty by up to the greater of 0.5 kW or
25%. If there is no close compatible capacity, the result is explicitly an
**unlisted estimate**. Price extrapolates linearly from the nearest same-class
capacity by proportional capacity distance, with low confidence, the reference
model and its source. It never presents that estimate as a listed SKU. Without
any price reference it remains unpriced. For example, the snapshot's smallest
PV listing is 5 kW, so a 1 kW PV requirement is estimated rather than silently
being paired with a 5 kW converter.

Above the largest listed rating, whole units cover the duty: a 4 MW array uses
16 listed 253 kW PV units, totalling 4,048 kW. This is a cost/capacity allowance;
parallel operation, phase balance and manufacturer support require engineering
confirmation. The same selected capacity, quantity, model and price reference
appear in calculation costs and inverter evidence.

A provided PV rating acts as a minimum for generated alternatives, so a small
inverter cannot carry into a much larger generated array. Exact quote-check and
saved exact-plan ratings are not silently resized. Excessive quoted loading is
flagged for model-specific review, not automatically declared electrically unsafe.

Backup sizing retains the existing screening margins: protected running load ×
1.25 for continuous output, and the greater of running/startup load × 1.10 for
surge. These are modelling margins, not manufacturer specifications. Battery
discharge power, state of charge, available energy, surge duration and temperature
remain separate checks. Single-hybrid output is shared between duties, not the
sum of PV and battery nameplates. A generated shared hybrid selects a listed model covering the greater
of its solar and backup duties, without first rounding through the PV catalogue. Separate/AC-coupled designs need routing and
islanding controls checked; no universal rule requiring the battery inverter to
equal the solar array is applied.

## What is not verified

The equipment price snapshot does not provide a complete electrical datasheet.
The app therefore does not certify maximum permitted PV power, cold-weather
string Voc, hot-weather MPPT voltage, string/MPPT current or Isc, phase selection,
temperature derating, BMS current, communication compatibility, or surge duration.
It returns this checklist with the exact evaluated capacities and labels product
compatibility as not verified. Required confirmation remains visible even when
capacity screening passes.

The existing monthly clipping approximation is retained. It is not PVWatts or
an hourly irradiance simulation, and a zero modeled loss is not evidence that
real-world clipping is zero. This change must not be presented as manufacturer
approval or a site-specific energy-yield guarantee.

## Primary references

- [PVWatts V8 API](https://developer.nlr.gov/docs/solar/pvwatts/v8/): default DC/AC ratio 1.2.
- [SMA oversizing prerequisites](https://manuals.sma.de/Business-Systeme-PL/en-US/16100253323.html): model-specific voltage, current, DC power and thermal limits.
- [Victron inverter/charger selection](https://www.victronenergy.com/inverters-chargers/help-me-choose): load, surge, battery voltage/current and temperature considerations.
- [Deye SUN-3–6K-SG04LP1 manufacturer datasheet](https://www.deyeinverter.com/deyeinverter/2021/09/07/%E3%80%90b%E3%80%91hybridinvertersun-3-6k-sg04lp1.pdf): an example of a 6 kW model permitting 7.8 kW DC. This specific historical datasheet is an example, not approval for every 6 kW inverter or later revision.

Earlier saved results remain readable and show a recalculate notice. They are
not rewritten or relabelled as having passed the new policy.
