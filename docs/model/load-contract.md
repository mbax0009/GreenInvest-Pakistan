# Load model contract

## Authoritative mode

- Quick: `quick_monthly_consumption_kwh` is authoritative.
- Detailed: appliance-derived `monthly_energy_kwh` is authoritative.

The two drafts persist when switching modes. They are never silently added
together.

## Formulas

Connected load:

`Σ(quantity × running watts) ÷ 1000`

Daily appliance energy:

`quantity × running watts × hours/day × days/week ÷ 7 ÷ 1000`

Monthly energy multiplies daily energy by calendar days only in selected active
months. Daytime, evening, and overnight fractions must sum to 1.0.

Maximum simultaneous power uses the entered maximum simultaneous quantity.
When it is absent, the service uses and discloses a conservative 70% quantity
screen and lowers confidence. Surge adds the largest active starting-power
increment to simultaneous running power.

Critical load uses only rows explicitly selected for backup. Future entries
remain separate unless they are also explicitly selected for backup.

## Reproducibility

The configuration stores load mode, source, model version, detailed confidence,
monthly current/future profiles, and a SHA-256 hash of the appliance inventory.
These values participate in configuration identity and exports.

Monthly modelling is screening resolution, not an hourly prediction.
