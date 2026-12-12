# GreenInvest Pakistan changelog

## [4.8.3] - 2026-12-12

- Start a fresh recommendation chart for the hosted project. Display only
  percentages and keep other project metrics, feedback and saved reports intact.

## [4.8.2] - 2026-12-12

- Separate screening suitability from evidence confidence. Display specific
  unresolved conditions and keep hard limits and weak price evidence active.
- Remove the example bill from new drafts. Cross-check real bills only.
- Show historical outcome counts and more precise percentages. Classify
  forwarded install and do-not-install labels consistently.
- Version the decision rules as 3.1.4-screening.

## [4.8.1] - 2026-12-12

- Pin Next.js 16.4.5 for the shared web and Windows interface.
- Keep the appliance planner and December price catalogue from 4.8.0.

## [4.8.0] - 2026-12-12

- Connect the shared web and Windows calculator to the detailed appliance
  model. Add rooms, seasonal schedules, time of use, surge, backup priorities
  and future additions. Preserve bill estimates when switching input methods.
- Recheck 870 listings on Solar Panel Prices and SolarPrice.pk. Listed PKR
  amounts were unchanged. The current importer clears 11 unsupported capacity
  and unit-rate values on excluded listings.
- Reuse source-balanced price calculations, stream monthly billing rows,
  defer report code and load product details only for component selection.
- Handle unavailable storage, invalid drafts and unreadable reports. Export
  unavailable payback values as JSON null so plans reopen in the browser.
- Publish the full application source together with build and test instructions.


## [4.7.2] - 2026-10-18

### Fixed

- Select real PV and hybrid inverter models from the dated equipment price
  snapshot, including listed capacities missed by the former fixed size ladder.
  Match the inverter class and known household phase; exclude unsuitable output.
- Correct derived inverter ratings in the snapshot: retain explicit output watts,
  exclude kVA/PV-input ambiguities and charge-controller/class conflicts. Keep
  original supplier prices and observation dates.
- Charge actual whole-unit listing prices for market-average and price-band
  modes. Keep selected models, manual rates and exact quotation overrides.
- Use clearly labelled, low-confidence extrapolation only when no reasonably
  close compatible capacity exists. Large arrays use whole listed units with
  explicit parallel-operation verification requirements.
- Show unavailable storage cost-per-kWh values without crashing the battery
  report when a selected backup battery shifts no everyday energy.
- Keep model, quantity, capacity and price evidence aligned throughout candidate
  evaluation, backup ladders and report downloads. Show the selected model and
  source listing in the result. Version the model as `3.1.3-screening`.


Product-facing release history for the official live calculator and standalone
Windows application. Downloadable files and integrity information are published
on the [release page](https://github.com/mbax0009/GreenInvest-Pakistan/releases).

## 4.7.1 — 18 October 2026

### Clearer inverter and storage recommendations

- Align the recommended PV inverter and its cost with the selected solar array.
- Show solar capacity, PV inverter power, separate backup inverter power and
  battery energy as distinct figures with explicit units.
- Explain backup sizing from protected running and startup loads. Battery kWh
  describes stored energy and duration; it is not the inverter's kW rating.
- Show one shared output for hybrid systems and retain exact installer quotes
  for assessment, including capacity and compatibility checks.
- Update report downloads and preserve historical saved reports for reference;
  recalculate to apply the current sizing assumptions.

## 4.7.0 — 9 October 2026

### The decision studio

- Redesign the website and Windows interface around a focused consumer journey.
- Add six calculator chapters and an editable final review, preserving all
  recommendation and installer-quote inputs.
- Keep one chapter menu at a time; remove the duplicate outer icon rail.
- Recompose all seven report sections, including the system diagram, investment
  and bill outlook, detailed battery evidence, comparisons, risks and downloads.
- Preserve pricing choices, saved results and click-to-run sensitivity and
  Monte Carlo. The calculation engine and tariff/pricing reference data are unchanged.
- Make the Windows download more visible, improve mobile and keyboard use,
  and refresh the public impact view without changing the recorded metrics.
- Use local fonts and lightweight CSS, with no new visual runtime dependency.
- Rebuild and test the standalone Windows package from the tagged source.

## 4.6.0 — 9 October 2026

### Market pricing and clearer bill assumptions

- Restore the GreenInvest logo in the website and bundled Windows interface.
- Add a dated equipment reference from SolarPanelPrices.pk and SolarPrice.pk,
  with five joint spending bands, market averages, searchable component choices
  and individual manual price overrides.
- Preserve exact installer quotations and separate installation allowances.
- Add optional recurring fixed charges, positive per-unit adjustments, tax and
  minimum-bill inputs without changing the existing base tariff schedule.
- Preserve historical saved plans and prevent different price selections from
  sharing an incorrect cached component cost.
- Update web dependencies to patched versions and verify bundled logos,
  pricing data, the desktop window and a real standalone calculation.

## 4.5.0 — 28 August 2026

### Brand and large-project release

- Apply the approved GreenInvest Pakistan identity to the web experience,
  browser metadata, repository presentation and Windows application.
- Extend commercial and industrial screening through 4 MW solar, 100 MWh
  storage and 6 MW of continuous battery-inverter capacity.
- Add large-project solar, panel, inverter, battery, balance-of-system and
  architecture price anchors with restrained procurement-scale savings.
- Replace a dense multi-megawatt combination grid with contextual candidates
  around connected load, energy use, bill target, backup duration, budget and
  available site area.
- Preserve the detailed household search and exact small-system price records.
- Add multi-megawatt proposal fields and itemised battery quotation inputs for
  commercial and industrial quote checks.
- Publish the same tested capability in the hosted calculator and standalone
  Windows application.

## 4.4.0 — 26 August 2026

### Tariff and consumer release

- Replace the previous tariff assumptions with the GreenInvest 2026 LESCO
  reference schedule.
- Add category-aware billing for residential, commercial, and industrial
  connections, including connected-load bands, time-of-use rates, and fixed
  charges where applicable.
- Apply nine residential consumption bands from lifeline through above 700
  units, with the selected connection phase determining the fixed charge.
- Keep agricultural pricing outside the supported calculator categories.
- Use concise reference-schedule language with a direct reminder to compare the
  selected rates with a recent bill.
- Preserve taxes, fuel and quarterly adjustments, duties, surcharges, minimum
  bills, and other utility items as visible additional-charge assumptions.
- Publish the same tariff logic in the hosted calculator and standalone Windows
  application.

## 4.3.0 — 24 August 2026

### Product release

- Publish the separate public release repository without proprietary
  model source or private operator tooling.
- Provide guided recommendation and installer quote-check journeys.
- Include recommendation, plan comparison, solar/inverter/battery sizing,
  seasonal bills, risks, on-demand sensitivity, Monte Carlo, evidence, and
  downloadable reports.
- Enforce desired-bill guardrails instead of presenting an over-limit result as
  compliant.
- Retain the latest Windows draft and completed result between restarts.
- Support report, configuration, evidence, plan, sensitivity, and Monte Carlo
  downloads from the standalone Windows shell.
- Reduce the standalone ZIP to approximately 152 MiB while preserving the full
  calculation engine and bundled browser runtime.
- Add complete Python-package licence collection, LGPL/GPL texts, Qt/PySide
  relinking information, exact source locations, and Chromium notices.
- Add a packaged interface smoke test and a real packaged recommendation test.
