# Default costs CSV schema

The column order is fixed at exactly 21 columns:

| Column | Contract |
|---|---|
| `record_id` | Required unique human-readable identifier |
| `equipment_type` | `solar_system`, `solar_panel`, `balance_of_system`, `battery`, `pv_inverter`, `battery_inverter`, `single_hybrid`, `ac_coupled`, or `modular_hybrid` |
| `pricing_mode` | `exact` or `range` |
| `technology` | Supported technology for the equipment category |
| `size_exact` | Required only for exact rows |
| `size_min`, `size_max` | Required only for range rows, inclusive |
| `size_unit` | `W` for the panel PKR/W curve, `kW` for solar/inverter/BOS/architecture, and `kWh` for battery |
| `fixed_cost_pkr` | Non-negative fixed component |
| `cost_per_unit_pkr` | Non-negative variable component |
| `total_cost_pkr` | Optional exact total used by exact anchors |
| `architecture_premium_pkr` | Non-negative architecture or integration premium |
| `effective_date` | ISO date, `YYYY-MM-DD` |
| `source` | Required for active rows |
| `confidence` | `High`, `Medium`, or `Low` |
| `active` | `Yes` or `No` |
| `region` | Normalised region; current defaults use `Pakistan` |
| `notes` | Human-readable scope clarification |
| `included_components` | Optional semicolon-separated component tokens already included in the price |
| `source_description` | More detailed provenance, including user-edit history |
| `editable` | `Yes` for records exposed by the in-app pricing editor, otherwise `No` |

Accepted `included_components` tokens are `pv_inverter`, `installation`,
`mounting`, `balance_of_system`, and `architecture_premium`. Blank means no
separately modelled component is evidenced as included. Tokens prevent duplicate
charges; they do not add a charge.

Range formula:

`fixed_cost_pkr + requested_size × cost_per_unit_pkr + architecture_premium_pkr`

Lookup priority is exact row, interpolation between bracketing exact rows,
covering range, then transparent extrapolation only for equipment types whose
market curve explicitly permits it. Panel component cost is calculated directly
as `solar kW × 1,000 × PKR/W`. No spreadsheet formulas are used.
