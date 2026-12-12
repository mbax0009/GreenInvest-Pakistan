# Screening assumptions

GreenInvest is a monthly decision-screening model. Its assumptions are visible, editable where appropriate, and preserved in downloaded evidence.

## Load and seasonality

- A typical monthly kWh value is expanded into 12 months using the selected property profile while preserving the exact entered annual average.
- Household profiles use lower winter and higher summer consumption. Full 12-month entry replaces the generated profile.
- Quick mode does not infer appliance-level demand, interval peaks, or real outage timing.

## Solar and roof

- City PV output is a geographic screening reference, adjusted by disclosed system losses.
- Entered roof area uses 5.5 square metres per kW as a capacity allowance.
- Orientation, shade, setbacks, structural condition, access, and exact panel layout require a site survey.

## Tariff and bills

- The default schedule selects one monthly slab from post-solar grid consumption and applies its base rate to that month's grid units plus its fixed grid charge.
- Taxes, fuel-price adjustments, quarterly adjustments, duties, surcharges, service charges, arrears, and other items are excluded unless entered manually.
- Export compensation and eligibility must be confirmed from the current utility agreement.

## Battery and backup

- Storage calculations distinguish nominal, everyday usable, reserved, and outage-start capacity.
- Continuous load, surge load, discharge capability, degradation, reserve, efficiency, and weak-month recharge are screened separately.
- Monthly energy balance is not an interval battery dispatch or an electrical protection design.

## Finance

- Discount rate, tariff escalation, maintenance, degradation, replacement timing, residual value, and financing terms are scenarios.
- NPV is the primary lifecycle value measure. IRR and payback can be unavailable or ambiguous.
- Sensitivity and Monte Carlo analyses run only when separately requested and describe configured ranges, not guaranteed probabilities.

The exact current values live in `data/assumptions.csv`, the configuration model, and generated calculation evidence. See [known limitations](known-limitations.md).
