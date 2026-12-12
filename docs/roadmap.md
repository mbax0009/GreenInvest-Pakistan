# Deliberately Deferred Features

The following features are intentionally deferred rather than represented with
unsupported precision.

Reviewed: 10 August 2026. Consumer decision correctness, quote checking, bill
targets, roof-space screening, mandatory-constraint handling, v3 model-output
compatibility, and the v4 responsive public experience are implemented; the
items below are not hidden completion gaps.

## Hourly engineering dispatch

- Hourly or sub-hourly load, PV, battery state of charge, inverter clipping,
  outage timing, and multi-day weather sequences.
- Validated weekday/weekend and school-holiday interval schedules.
- Product-specific battery current, C-rate, thermal, cycle/calendar ageing, and
  hybrid-inverter battery-port models.
- Protection coordination, cable sizing, earthing, structural loading,
  setbacks, fire safety, and installer design.

## Authoritative market and policy data

- Official dated tariff packs for every utility, customer category, slab,
  tax, surcharge, demand-charge, and export-settlement combination.
- Versioned panel, inverter, battery, chemistry, warranty, installer-quality,
  and after-sales catalogues.
- Grid interconnection approval, policy, legal, or regulatory determinations.
- Automatic live tariff, exchange-rate, vendor-stock, and quotation-price
  feeds. Until versioned authoritative sources exist, inputs remain explicit
  and dated.

## Account services and document automation

- Persistent user accounts, database-backed saved plans, share links, and
  multi-user permissions.
- OCR of bill images and installer quotations.
- PDF report generation. v4 provides configuration JSON, compact CSV, full
  report JSON, and concise Markdown.
- Installer marketplace, quote solicitation, payments, procurement, and
  project-management workflows.

## Broader lifecycle scope

- Product-specific embodied carbon, recycling, disposal, insurance claims, tax
  incentives, and decommissioning.
- Income-based affordability or credit suitability.
- A full utility export-credit bank with annual settlement across account
  years.

The on-demand sensitivity and uncertainty tools remain screening analyses.
They do not convert the monthly model into an engineering simulation.

## Performance acceleration

- Persistent cross-session result caches, distributed workers, and
  multi-process candidate evaluation. The current API intentionally uses only
  small time-limited in-memory caches.
- GPU or compiled numerical kernels.

These are deferred until production profiling justifies their operational
complexity. Safe memoization, vectorization, batching, or parallelism may be
added later; heuristic pruning that can change the winner is not deferred—it is
explicitly prohibited.
