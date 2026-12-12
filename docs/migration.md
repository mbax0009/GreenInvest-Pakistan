# Application, model, data, and output migration

Reviewed: 10 August 2026

## V4 application runtime

The public application moved from Streamlit to a statically exported Next.js
interface served by FastAPI. The Python screening engine, saved-plan contract,
research commands, pricing catalogue, and v3 model/output identities remain
compatible. Streamlit, Plotly, and PyArrow are optional development or legacy
dependencies and are not installed in the production image.

Production entry points are `greeninvest.api.main:app`, `/api/health`,
`/api/meta`, `/api/calculations`, `/api/calculations/sync`, and
`/api/saved-plans/inspect`. The web export
is built into `frontend/out/` and served by the same process, so a standard
deployment needs no database, Node.js runtime, WebSocket, or external
calculation service.

Stateless hosts advertise synchronous calculation mode through `/api/meta`.
The browser then submits the same complete model input to one request rather
than polling process-local background state. Docker and local installations
retain the original background endpoint and measured stage updates.

## V3 model and output contract

The live planner writes model `3.1.0-screening` and output schema `3.0`. Earlier
outputs are not silently relabelled because they lack the current energy,
pricing-evidence, load-profile, decision-trace, and provenance contracts.

| Earlier field or behavior | Current treatment |
|---|---|
| Generic recommended plan | Selected, financial, backup-compliant, combined, and future-ready roles |
| Monthly number plus separate backup editor | Quick monthly mode or one authoritative appliance inventory |
| Future-growth percentage mixed into current use | Separate future appliances/energy and start year |
| Backup loads re-entered elsewhere | Only inventory rows explicitly included in backup |
| Python solar/battery/inverter rates | Inert legacy import fields; never live fallback pricing |
| Nearest-size or above-catalogue curve | Exact, interpolation, range, or unpriced |
| Roof/grid feasibility | Removed from decisions, scoring, ranking, and confidence |
| `export_dependence_percent` | Compatibility alias; outputs use `export_share_percent` |
| `bill_coverage_percent` | Compatibility alias; solar fraction and bill offset are separate |
| Bill savings containing maintenance | Gross bill reduction and first-year net energy benefit |
| Cost per shifted kWh | Acquisition ratio plus a separately disclosed LCOS |
| One opaque recommendation | Component decision trace with metric, threshold, status, explanation, and action |

## Unified default-cost migration

The old three-column solar table is preserved unchanged at
`data/archive/default_costs_legacy_backup.csv`. The live
`data/default_costs.csv` has an exact 19-column schema covering solar, battery,
inverters, architecture premiums, and explicit component inclusion.

The enforced pricing contract is **Option B**: every `solar_system` record is
an installed-system price that includes one standard PV inverter. Its
`included_components` value is `pv_inverter`, so the component ledger does not
charge that inverter again. Hybrid, AC-coupled, and modular records are only
incremental architecture upgrades; batteries and battery inverters remain
separate components unless an exact user quotation marks them included.

The one-time migration:

1. validates the complete legacy source;
2. preserves every exact legacy solar total;
3. adds explicitly sourced range records for supported technologies;
4. writes a temporary unified CSV;
5. validates the full temporary catalogue atomically;
6. refuses to overwrite an existing backup unless `--overwrite` is supplied;
7. atomically replaces the output only after validation succeeds; and
8. writes a readable migration report.

Example:

```powershell
.\.venv\Scripts\greeninvest-migrate-costs `
  --source outputs\migration-fixture\legacy-costs.csv `
  --backup outputs\migration-fixture\legacy-backup.csv
```

The source path is replaced in place only after its temporary unified
catalogue validates. Capture the command output when an additional run report
is required; the repository migration is documented in
`archive/engineering-history.md`.

Normal catalogue maintenance does not rerun migration. Follow
`pricing/update-guide.md`, preserve stable record IDs, update the
effective date and source, and validate the entire file before release.

## Consumer workflow

The v4 homepage offers **Recommend my solar system** and **Check an installer
quote**. Both enter the same three-step decision brief and retain access to the
complete `PlanConfig` through optional expert JSON or a GreenInvest import.

After a successful calculation, the public result is separated into **Why this
answer**, **Battery & backup**, **Bills & energy**, and **Evidence & downloads**.
Configuration JSON, concise Markdown, summary CSV, full evidence JSON, and an
exact saved plan remain available where applicable.

The editable draft is stored in the browser. A successful calculation replaces
the displayed result; failed or interrupted work leaves the draft intact.
Importing a downloaded exact-plan JSON creates an editable draft that must be
recalculated against the receiving deployment's current data.

## Legacy calculator

The historical annual calculator remains isolated under
`legacy/calculator.py`. Root `calculator.py` is only a compatibility import for
regression tests. The v4 API and public frontend do not import it.

Opaque legacy fields such as `policy_risk`, `affordability_score`,
`final_viability_score`, and `quant_engineering_fit_score` are not mapped into
consumer recommendations.

## Research output migration

New research artifacts use V3 filenames and preserve:

- model and schema versions;
- tariff and solar-resource versions;
- cost-catalogue schema version;
- raw file and active-record SHA-256 identities;
- latest catalogue effective date;
- configuration and source-set identities;
- generation timestamp; and
- random seed where applicable.

The deterministic scenario generator uses the same authoritative load and cost
services as the UI. Price-impact analysis compares two validated catalogues
against a fixed fixture and never modifies either catalogue.

For any other historical artifact:

1. preserve the original;
2. validate its legacy schema;
3. recreate missing assumptions explicitly;
4. run the current core model;
5. write full version, identity, timestamp, hash, and seed metadata; and
6. retain failed rows instead of filling missing assumptions silently.
