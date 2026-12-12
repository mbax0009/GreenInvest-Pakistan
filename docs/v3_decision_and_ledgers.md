# V3 calculation contracts retained by GreenInvest v4

GreenInvest v4 changes the public interface and runtime, not these independently
versioned physical, billing, finance, and decision identities.

## Monthly energy ledger

For each month:

```text
generation
= direct solar use
+ battery charge input
+ export
+ curtailed solar

battery charge input
= battery delivery to load
+ battery losses
+ change in stored energy

electricity demand
= direct solar use
+ battery delivery to load
+ grid purchases
+ outage-unserved energy
```

Normal grid-connected months have zero outage-unserved energy. Backup screening
reports outage shortfall separately; it never converts that shortfall into a
grid purchase.

The five consumer energy metrics are:

```text
self-consumption ratio
= (direct solar use + battery delivery) / solar generation

solar fraction
= (direct solar use + battery delivery) / electricity demand

grid dependence
= grid purchases / electricity demand

export share
= exported solar / solar generation

bill offset
= (bill before solar - bill after solar) / bill before solar
```

## Monthly billing ledger

In flat-tariff mode:

```text
baseline energy charge = load × import tariff
grid-import energy charge = grid purchases × import tariff
requested export credit = exports × export rate
```

Eligible export credit is capped by the selected settlement rule. The default
`Energy charges only` rule prevents credit from offsetting fixed, demand, tax,
or surcharge components.

```text
bill before solar
= baseline energy charge
+ fixed charge
+ demand charge
+ tax
+ surcharge

bill after solar
= grid-import energy charge
+ fixed charge after solar
+ demand charge after solar
+ tax after solar
+ surcharge after solar
- eligible export credit
```

A configured minimum-bill floor is then applied. Annual bill values are the sum
of the twelve monthly rows.

Investment value remains separate:

```text
gross bill reduction = bill before - bill after

net energy benefit
= gross bill reduction
- maintenance
- insurance
- other operating costs
- replacements
+ residual value
```

Financing results report down payment, instalments, fees, grace period, balloon
payment, debt-service coverage, and financed NPV separately from the utility
bill.

## Constraint decision table

| Candidate check | Mandatory treatment |
|---|---|
| Backup hours | Exclude on failure when backup is mandatory |
| Battery energy | Exclude on failure when backup is mandatory |
| Inverter continuous output | Exclude on failure when backup is mandatory |
| Inverter surge output | Exclude on failure when backup is mandatory |
| Battery discharge output | Exclude on failure when backup is mandatory |
| Weak-month recharge | Exclude on failure when backup is mandatory |
| Entered roof-space limit | Exclude on failure when roof space is mandatory |
| Budget | Exclude when budget is mandatory |
| Export share | Exclude when export is mandatory |
| Grid dependence | Exclude when grid reduction is mandatory |
| Bill offset | Exclude when minimum bill coverage is mandatory |
| Payback | Exclude when payback is mandatory |
| NPV | Exclude when minimum NPV is mandatory |

The decision contract is:

```python
RecommendationBundle(
    selected_plan,
    financial_plan,
    backup_compliant_plan,
    combined_plan,
    future_ready_plan,
    alternative_plans,
    conflict_messages,
    no_solution_reason,
)
```

`combined_plan` is selected only from candidates that pass every mandatory
constraint. If that eligible set is empty, the decision code is
`NO_FULLY_COMPLIANT_PLAN`.

Roof screening uses:

```text
usable roof area = total roof area × usable roof percentage
roof capacity limit = usable roof area ÷ 5.5 m²/kW
```

This is a disclosed area allowance only. It does not claim a feasible panel
layout, measured shading result, structural capacity, safe access, or installer
approval.

## Backup formula and precision

The static screening window uses:

```text
usable fraction = depth of discharge - emergency reserve
delivered energy = nominal battery × usable fraction × efficiency × derating
backup hours = delivered energy / critical continuous load
required nominal battery
= required hours × critical load
/ efficiency
/ derating
/ usable fraction
```

Continuous inverter output, inverter surge output, and battery discharge output
must also pass.

Four cases are shown:

- full-charge best case;
- expected state-of-charge case;
- reserved-backup case;
- degraded-battery case.

Low-confidence capacity results are shown as practical ranges, such as
“approximately 130–140 kWh,” rather than as engineering precision.

## LCOS definition

V3 LCOS is:

```text
discounted (
  initial storage cost
  + storage replacements
  + incremental storage maintenance
  + financing cost
  + charging opportunity cost
  - residual value
)
/
discounted battery energy delivered to load
```

The separate simple acquisition-cost metric remains:

```text
initial battery cost / undiscounted lifetime shifted energy
```

It is never labelled LCOS.

## Catalogue pricing contract

Each project-cost component is priced independently:

```text
project cost
= solar equipment
+ battery equipment
+ PV inverter
+ battery inverter
+ architecture premium
+ normalized quotation scope items
```

The lookup order is exact catalogue row, linear interpolation between exact
rows, matching range, then unpriced. Nearest-size substitution, extrapolation,
and hidden Python fallback rates are prohibited. A selected user quotation can
replace catalogue evidence only for that exact proposal, and an included
component is never charged twice.

Every priced component carries record ID(s), method, source label, source URL,
effective date, region, confidence, unit, base estimate, and displayed range.
The raw catalogue file hash and normalized active-record hash accompany the
calculated bundle and exported artifacts.

## Detailed load contract

For each appliance row:

```text
active-month energy
= quantity × running watts × hours/day × days/month / 1000

simultaneous running demand
= simultaneous quantity × running watts / 1000

startup surge
= simultaneous running demand
+ largest(starting watts - running watts)
```

Annual energy respects `active_months`. Current, future, and backup inclusion
flags are independent. Future rows do not alter present-day savings; backup
screens include only explicitly selected backup rows.
