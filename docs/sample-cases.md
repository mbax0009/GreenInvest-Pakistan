# Synthetic sample cases

These examples demonstrate the intended decision workflow. They are not customer records, purchase advice, or promised outputs; exact results can change with model, tariff, and catalogue versions.

## Case A - household recommendation

- Lahore household
- 800 kWh typical monthly average, using the generated seasonal profile
- PKR 45,000 current average bill
- PKR 1.2 million comfortable budget
- 90 square metre roof, 80% usable, treated as a preference
- Solar bill reduction is the main goal; backup is not mandatory

Expected use: compare the primary, best-financial, and lowest-bill plan roles; review the monthly bill ledger; then run sensitivity only if the household wants assumption stress testing.

## Case B - backup-led household

- Islamabad household
- 550 kWh typical monthly average
- PKR 35,000 current average bill
- 4 hours of preferred backup at 0.9 kW, 1.5 kW surge
- Battery and solar budget entered as a preference

Expected use: inspect the battery-capacity formula, continuous and surge checks, outage-start state-of-charge cases, weak-month recharge, lifecycle battery cost, and solar-only counterfactual before accepting any storage recommendation.

## Case C - installer quotation check

- Karachi shop
- 1,200 kWh typical monthly average
- An itemised 10 kW solar proposal with inverter, panel count, brands, battery option, and total quoted price
- Budget and roof constraints entered from the real site evidence

Expected use: compare quoted and recommended size, price difference, expected generation, bill outcome, backup capability, issue list, and questions to take back to the installer.

## Case D - industrial multi-megawatt pre-feasibility

- Punjab industrial facility with a 4,000 kW sanctioned load
- Approximately 400,000 kWh typical monthly use with the industrial seasonal profile
- 3,200 kW of essential running load and 4,500 kW starting/surge load
- Four hours of preferred outage support
- Multi-billion-PKR budget entered as a preference, not a guaranteed tender price

Expected use: compare load-matched solar options through 4 MW, storage options
around the calculated backup requirement, inverter headroom, industrial
time-of-use bills, lifecycle value and the explicit pre-feasibility limitations.
The result must be followed by interval-data analysis, grid and protection
studies, site engineering and competitive quotations.

For a reproducible audit, download the configuration JSON, plain-language report, CSV summary, and exact saved plan from the result.
