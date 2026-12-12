# Known limitations

Reviewed 27 August 2026.

## Screening resolution

- Energy, dispatch, and billing reconcile monthly rather than hourly or sub-hourly.
- Quick mode infers a demand shape from a customer profile. Detailed mode uses the appliance inventory but still does not simulate interval-by-interval dispatch.
- Monthly battery shifting does not reproduce real outage timing, weather sequences, or continuous state-of-charge trajectories.
- Startup surge is a screening estimate, not a protection or motor-start study.

## Site, safety, and utility scope

- Entered roof area uses a 5.5 m²/kW screening allowance. Orientation, measured shading, structure, setbacks, fire access, obstructions, and exact panel layout remain outside the model.
- Grid capacity, sanctioned load, phases, interconnection approval, export permission, metering, and utility eligibility require external confirmation.
- GreenInvest does not design strings, MPPT allocation, phase balancing, anti-islanding, transfer switching, protection coordination, earthing, cables, or breakers.
- Equipment compatibility, warranties, thermal limits, communications, and installation quality require product data and qualified engineering review.

## Tariff and billing evidence

- The supplied default schedule is a monthly slab tariff: one selected base rate applies to all billed grid units in that month.
- Its official notification, effective date, protected-consumer treatment, customer category, and utility-area applicability were not supplied.
- Base rates exclude taxes, fuel price adjustments, quarterly tariff adjustments, duties, surcharges, meter/service charges, arrears, and other bill items unless entered.
- Time-of-use remains a weighted monthly approximation without measured peak/off-peak intervals.
- Export payout, eligibility, expiry, and carry-forward terms require confirmation from the applicable agreement and utility.
- The entered actual bill is not silently substituted into the reconstructed tariff ledger. A large gap lowers confidence and prompts review.

## Cost and quotation evidence

- `data/default_costs.csv` is a maintained screening catalogue, not a live vendor feed.
- Range records and dealer estimates are provisional market evidence.
- Commercial and industrial volume-price anchors are maintained screening
  assumptions, not tender evidence. The published envelope ends at 4 MW solar,
  100 MWh storage and 6 MW continuous battery-inverter capacity.
- Price evidence labels exact references, interpolation, declared ranges and
  boundary-curve estimates; unsupported sizes or technologies remain unpriced.
- A user quotation applies only to that exact proposal and is not reused to price alternatives.
- GreenInvest cannot verify invoice scope, brand authenticity, availability, taxes, installer competence, or warranty enforceability.
- Multi-megawatt projects require interval load data, electrical studies,
  interconnection review, protection design and competitive supplier quotations;
  the GreenInvest result remains a pre-feasibility screen.

## Financial evidence

- Results are scenarios, not investment, lending, tax, or procurement advice.
- Escalation, discount, maintenance, replacement, and residual-value assumptions are uncertain.
- IRR can be ambiguous for non-conventional cash-flow patterns; NPV remains the primary decision metric in those cases.
- Monte Carlo results describe configured distributions rather than every real-world risk.
- Income-based affordability and credit suitability are not assessed.

## Public deployment and persistence

- Shared deployments must set `GREENINVEST_PUBLIC_MODE=1` to prevent visitors from changing the process-wide pricing catalogue.
- Stateless deployments must set `GREENINVEST_SERVERLESS=1`; their calculation progress is an elapsed-time activity display rather than per-stage polling.
- Local catalogue edits are file-based and are not a multi-user administration system.
- The latest draft and result persist on the consumer's device, and saved plans can be downloaded; GreenInvest does not provide consumer accounts, cross-device result sync, server-side plan libraries, or recovery after local browser data is cleared.
- Imported configurations and saved-plan files may contain sensitive information even though the default app requires no account.
- Browser drafts remain on the device, but submitted calculation inputs are sent to the deployment's FastAPI service and can be retained temporarily in bounded process memory.
- Anonymous impact records use random hashed browser-session tokens; a session is not a verified unique person, repeat analyses are intentional separate completions, city is coarse self-selected geography, analysed PKR value is not installed investment, and voluntary feedback is not representative of every visitor.
- Optional comments can contain identifying information despite the warning; deployment operators remain responsible for access, retention, deletion, and applicable privacy requirements.
- Stateless hosts disable file-backed impact collection. Central feedback and metrics remain unavailable until the operator applies the checked-in private database migration and configures its server-only credentials.
- The anonymous impact endpoints do not authenticate people; browser tokens can be cleared and automated or repeated submissions can distort counts. Treat the dashboard as pilot monitoring, not audited population statistics. SQLite is intended for a modest pilot, not high-volume analytics.
- The protected owner console is token-based rather than a multi-user account system. Operators must keep the token secret, rotate it after suspected exposure, restrict database access, and define retention and deletion procedures.

## Data confidence

- City solar yield and monthly profiles are screening references, not a site irradiance study.
- Pricing, tariffs, fuel adjustments, policy, and equipment availability can change after publication.
- Confidence labels express evidence quality within the model; they are not statistical guarantees.

Final site suitability, utility approval, protection design, equipment compatibility, and installation must be confirmed by a qualified installer and the relevant utility.
