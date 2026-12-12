# Choose equipment prices

In the calculator's **Equipment pricing** chapter, choose a pricing method:

- **Market average:** compares similar rated capacities, averages duplicate
  model listings within each source, then gives the available sources equal
  weight. Panels use PKR/W, inverters PKR/kW and batteries PKR/nominal kWh.
- **Five joint price bands:** Economy, Value, Balanced, Higher spend and Premium
  spend select the minimum, lower quartile, median, upper quartile and maximum
  comparable component rates. These are price bands, not quality rankings.
  Installation and balance-of-system allowances stay independent.
- **Individual components:** search all imported listings by brand, model or
  capacity. Choose panels, an on-grid inverter, a hybrid/storage inverter and a
  battery independently. Unselected components use a comparable market average.
  Only equipment needed by the chosen architecture is charged. A manual rate
  overrides that component's listing; clear it to return to the selected listing.
- **Previous catalogue:** retains the earlier estimates for historical comparison.

An individually selected inverter or battery is priced in whole units, rounded
up to cover the requested capacity. This is a procurement allowance, not an
assertion that the units can be wired in parallel. Individually selected panels
use the published per-watt rate against theoretical DC capacity; product tables
sometimes list several wattages under one name or inconsistent panel totals.
Always obtain a module-rounded, engineered quote before purchase.

The same price choice is used throughout optimisation, battery comparisons,
financial projections, sensitivity and Monte Carlo analysis. Installer-entered
exact quotation amounts continue to take priority for the proposed system.
Structure, mounting, wiring, protection, labour and other installation scope are
budgeted independently and are not removed by a manual panel price.

## Sources and boundaries

Snapshot observed **12 December 2026**, from:

- [Solar Panel Prices](https://solarpanelprices.pk/) and its paginated inverter
  and battery categories.
- [SolarPrice.pk panels](https://www.solarprice.pk/solar-panels),
  [inverters](https://www.solarprice.pk/inverters) and
  [batteries](https://www.solarprice.pk/batteries).

Product listings take precedence over headline tickers or promotional/bulk
benchmarks. Duplicate model names do not get extra weight. Inverter and battery
averages use ratings near the closest available capacity (75%–150% of that
rating). At sizes above available units, the highest comparable ratings remain
retail-based cost allowances; no unsupported bulk discount is invented.

The current storage performance model is LiFePO4. Lead-acid, tubular,
unconfirmed-chemistry and incompatible low-voltage batteries remain visible but
disabled. Off-grid and unidentified inverter types are likewise not substitutes
for a grid-connected model. A listed eligible product still requires a technical
compatibility check; no source independently verifies a complete system design.

Prices exclude any taxes, delivery or services not explicitly listed by the
supplier. Dates are observation dates, not verified supplier effective dates.
The catalogue is a dated offline snapshot, not a live or guaranteed-price feed.

## Match a utility bill without changing base tariffs

The optional bill section accepts a simplified percentage tax, other recurring
fixed charges, positive per-import-kWh adjustments and a minimum payable bill.
Per-unit adjustments fall with purchased grid units; fixed charges do not.
Energy-only export credits do not erase taxes or recurring adjustments.

Defaults are zero. No tax rate, protection entitlement or fuel adjustment is
invented, and the entered bill is not used to force an artificial match. Avoid
double-counting tax-inclusive rates, arrears, penalties or one-off costs. Actual
tax bases, exemptions, time-of-use hours, negative adjustments and utility rules
can differ. The existing tariff schedule and settlement rules remain unchanged.

## Maintaining the snapshot

`scripts/refresh-market-prices.py` is a maintenance-only importer requiring
Beautiful Soup. It prints a new JSON snapshot for review, including all category
pages. It does not run in normal use or install anything on consumers' machines.
Review changed rates, capacities, eligibility and source markup before replacing
`data/market_prices.json` and shipping a new app. A stale saved configuration is
asked to refresh explicitly; its frozen saved result is not modified.
