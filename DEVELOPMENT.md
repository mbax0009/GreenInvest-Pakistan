<p align="center">
  <img src="docs/images/greeninvest-logo-detailed.png" alt="GreenInvest Pakistan" width="720">
</p>

<p align="center">
  <img alt="GreenInvest version 4.8.2" src="https://img.shields.io/badge/GreenInvest-v4.8.2-0E7658?style=flat-square">
  <img alt="Built for Pakistan" src="https://img.shields.io/badge/built_for-Pakistani_homes_%26_businesses-F3C969?style=flat-square">
  <img alt="Next.js interface" src="https://img.shields.io/badge/Next.js-16-10251F?style=flat-square&logo=next.js&logoColor=white">
  <img alt="FastAPI calculation service" src="https://img.shields.io/badge/FastAPI-0.141-0E7658?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="Public source" src="https://img.shields.io/badge/status-public_source-1A7782?style=flat-square">
</p>

<p align="center"><strong>One clear answer about solar, storage, inverter capacity, cost, and the bill that may remain.</strong></p>

<p align="center">
  <a href="https://github.com/mbax0009/GreenInvest-Pakistan/releases/latest/download/GreenInvest-Windows-x64.zip"><strong>Download the Windows app</strong></a>
  | <a href="https://github.com/mbax0009/GreenInvest-Pakistan/releases/latest">View the latest release</a>
  | <a href="https://greeninvest-pakistan.vercel.app/">Optional hosted beta</a>
</p>

GreenInvest Pakistan helps households, businesses and industrial operators decide whether solar makes sense for their site. It turns electricity use, the current and desired bill, budget, available area, and backup needs into a practical recommendation with the assumptions left visible. Commercial and industrial screening extends to 4 MW solar, 100 MWh storage and 6 MW of continuous battery-inverter capacity.

## Estimate from appliances

In **Electricity use**, choose **Appliances** and add devices room by room.
Use a preset as a starting point or enter a custom device. Check the wattage
against the device label. Set the count, effective hours, weekly use and months,
then adjust daytime and evening shares as needed. The remainder is overnight.
Enter separate rows for identical devices with different schedules.

For backup, mark devices to keep on and choose **Include outage backup** in
**Design limits**. Review running and starting power before calculating.
Opening either bill tab switches back to bill-based sizing and keeps your
inventory in the local draft. Export your configuration from **Evidence &
downloads** to transfer the appliance list to another device.

## Decision questions

1. Should I install solar?
2. What solar, battery, and inverter capacity fits my needs?
3. What could the complete system cost?
4. What could my electricity bill become?
5. Why did GreenInvest reach this answer?

### Equipment prices that fit your purchase

The updated calculator offers a market average, five joint equipment price bands,
or individual source-listed panels, inverters and batteries with manual price
overrides. Search by brand, model or capacity in the **Equipment pricing** chapter.
Prices are a dated, offline-ready snapshot, not a guaranteed supplier quote.
Optional recurring bill adjustments and tax inputs help reflect your own utility
bill without changing the base tariff schedule. [See how pricing works](docs/EQUIPMENT-PRICING.md).

> [!IMPORTANT]
> GreenInvest is an independent screening tool, not a final engineering design or purchase guarantee. Before installation, ask a qualified professional to verify the roof, shading, structure, wiring, protection, earthing, equipment compatibility, utility requirements, and final quotation.

## Start here

### Windows 10 or 11 - recommended

1. [Download `GreenInvest-Windows-x64.zip`](https://github.com/mbax0009/GreenInvest-Pakistan/releases/latest/download/GreenInvest-Windows-x64.zip).
2. Extract the entire ZIP to a normal folder.
3. Open `GreenInvest.exe` inside the extracted `GreenInvest` folder.

The GitHub release page should show **v4.3.0 or newer**. The extracted folder
also contains `RELEASE-MANIFEST.txt`, which identifies the bundled application
and model versions. After completing a calculation, the result bar contains
**Recommendation**, **Compare plans**, **Battery & backup**, **Bills & energy**,
**Risks**, **Sensitivity & Monte Carlo**, and **Evidence & downloads**.

The Windows package contains the complete premium interface, calculation
engine, Python runtime, and Qt WebEngine desktop runtime. It needs no Python,
Node.js, .NET installation, browser, terminal, Vercel account, or hosted
calculation service. The latest draft and completed recommendation stay on that
Windows account between app restarts, and generated reports save to Downloads.
Keep `GreenInvest.exe` and its `_internal` folder together.

> [!WARNING]
> Do not use GitHub's **Code > Download ZIP** or the automatically generated
> **Source code** archives when you want the app. Those downloads are developer
> source and intentionally do not contain `GreenInvest.exe`. Use the Windows
> app link above.

The preview package is not code-signed, so Windows SmartScreen may display an
unknown-publisher warning. Only run a package from the official release page.

### Browser beta - optional

The [hosted beta](https://greeninvest-pakistan.vercel.app/) is available when a
browser link is more convenient. The Windows app does not use or depend on it.

### Developers

Source-code setup, Docker, testing, and hosting instructions appear after the
consumer guide. They are not required to use the Windows app.

## Choose how to start

The home page offers two guided journeys:

| Journey | Choose this when | What you receive |
| --- | --- | --- |
| **Recommend my solar system** | You are starting with your electricity use and goals | A solar, battery, inverter, cost, bill, and confidence recommendation |
| **Check an installer quote** | An installer has already offered a system | An independent check of its size, price, savings, storage, and fit |

No solar expertise is required. The calculator saves an unfinished draft in the browser, shows genuine calculation stages, and lets you download the assumptions and result for later comparison.

When a person enters one average monthly-use figure, GreenInvest preserves that
exact 12-month average and automatically applies the selected property type's
seasonal shape. For a typical household this means lower winter use and higher
summer use. Every generated month remains visible and editable in **12-month
detail**.

## What to have ready

GreenInvest works best with:

- monthly electricity use in units (kWh), ideally from 12 recent bills;
- the current average bill and the bill outcome you want;
- a comfortable maximum budget;
- roof area, if known;
- essential loads and desired backup hours during outages; and
- the itemised equipment and prices from an installer quote, when checking one.

Missing information is allowed. GreenInvest reports uncertainty instead of presenting incomplete evidence as certainty.

## What the decision includes

- an overall **yes**, **yes with conditions**, or **no** screening verdict;
- recommended solar, battery, inverter, and system architecture;
- estimated upfront cost, payback, long-term value, and confidence;
- monthly electricity, grid-import, export, and before/after bill ledgers;
- battery economics kept separate from outage-protection value;
- side-by-side primary, financial, backup, bill, combined, and diagnostic plans;
- a structured risk register, input validation, confidence dimensions, and bill reconciliation;
- bill-target results, battery capacity states, backup alternatives, and future-load strategies;
- optional sensitivity and reproducible Monte Carlo uncertainty analysis, run only when requested;
- requirements met, trade-offs, limitations, and recommended next steps; and
- downloadable reports, configuration, spreadsheet summary, and integrity-checkable saved plan.

## Detailed analysis, only when wanted

The ordinary recommendation stays focused on the consumer decision. Its result
tabs still provide the full audit behind that answer:

- **Battery & backup** shows the capacity formula, usable and nameplate energy,
  continuous and surge-power checks, battery discharge capability, four outage
  starting-charge cases, weak-season recharge, lifecycle cost of storage, and a
  like-for-like comparison with the same solar system without a battery.
- **Bills & energy** shows monthly energy and bill accounting, including energy
  charges, fixed and demand charges, tax, surcharge, export credits,
  minimum-bill adjustments, and the exact tariff schedule used.
- **Evidence & downloads** shows the load evidence, every decision-rule check,
  price provenance, candidate audit, and downloadable calculation records.

Sensitivity and Monte Carlo are deliberately opt-in. Opening a recommendation
does not run either one. **Run sensitivity analysis** tests documented lower and
upper values one input at a time. **Run Monte Carlo simulation** samples the
documented uncertainty ranges and reports percentiles, positive-NPV frequency,
standard error, influential-driver correlations, battery-only NPV, and
reproducible run data. Each begins only after its separate button is selected.

## How roof space is used

If roof area is known, GreenInvest converts the entered total area and usable
share into a screening capacity using **5.5 m² per kW**. It can be treated as a
guide or as a mandatory maximum. Leaving roof area unknown does not restrict the
recommendation.

This is not a panel layout or structural survey. Shade, orientation, access,
setbacks, fire safety, roof strength, and the exact number of panels still need
to be checked on site by a qualified installer.

## Pakistan electricity tariffs

GreenInvest applies separate 2026 LESCO reference schedules for residential,
commercial, and industrial consumers. Residential energy passes progressively
through nine consumption bands and uses a single- or three-phase fixed charge.
Commercial and industrial consumers enter their connected load so the engine can
select the matching load category, per-kW fixed charge, and regular or
peak/off-peak rates. Agricultural tariffs are not included.

> [!WARNING]
> A real electricity bill can include taxes, fuel-price adjustments, quarterly tariff adjustments, duties, surcharges, meter or service charges, minimum bills, arrears, and other utility or regulatory items. These can make the final bill higher than the base-tariff estimate unless they are entered manually. Always compare the result with a recent bill and the latest applicable utility or NEPRA notice.

See [Pakistan tariff assumptions](TARIFFS.md) for every rate, category boundary,
calculation rule, and evidence limitation.

## Privacy and anonymous project evaluation

An unfinished draft and the latest completed result stay in local browser storage on the device. Information is sent to the calculation service only when **Calculate my decision** is selected. The service also keeps a small, temporary in-memory result cache for efficient repeat requests; that server cache is separate from the consumer's device copy.

After a result appears, deployments with durable impact storage record a minimal anonymous event: salted hashes of random analysis and session identifiers, selected city, broad property segment, journey, verdict group, selected capacities and cost, and evaluated-candidate counts. The public dashboard recomputes its totals from those central project records and ignores duplicate delivery retries. It does **not** store a name, email, IP address, user agent, account number, raw bill, consumption profile, budget, roof details, or downloaded plan in the impact tables.

The end-of-analysis survey is optional. Feedback is stored only after explicit permission for anonymous project evaluation. The dashboard publishes aggregate counts only, never individual answers or comments, and withholds any understanding percentage until the minimum consenting sample is reached.

On the hosted service, a successful feedback confirmation means the anonymous response has reached the project owner through the central impact store. Optional comments remain private to the protected owner dashboard. If central delivery is unavailable, GreenInvest says so and does not pretend that the owner received the response.

In the official Windows desktop edition, the interface and calculation service run on the same computer. A hosted website, Vercel account, and internet connection are not required for calculations. When the device is online, v4.2.1 and newer forward only the documented minimal anonymous analysis event and feedback for which the person explicitly granted evaluation permission to the GreenInvest central project store. No calculation inputs, name, email, IP address, bill, budget, roof details, or account number are included. If the device is offline, the response remains local and the interface says it has not reached the owner.

Read [anonymous impact measurement and privacy](docs/impact-and-privacy.md) for every stored field, evidence threshold, deployment control, and limitation. Electricity bills, addresses, account numbers, installer documents, and downloaded plans can contain sensitive information; never attach them to public issues or commit them to the repository.

## Anonymous impact dashboard

The [impact dashboard](https://greeninvest-pakistan.vercel.app/impact/) tracks completed analyses, anonymous sessions, cities, quotation checks, residential and commercial segments, capacities evaluated, approximate PKR system value, recommendation outcomes, and consenting feedback scores for the deployment that serves it.

The homepage presents a compact live snapshot of completed analyses, cities represented, configurations evaluated, and approximate PKR value assessed. Its counters load only when the section enters view, animate once, and link to the detailed impact breakdown. They describe screening activity—not confirmed purchases or installations.

Its language is intentionally conservative: sessions are not claimed as verified people, analysed value is not claimed as installed investment, and feedback statements always name their denominator. If durable collection is not configured, the page says so and displays an empty state rather than invented numbers.

The project owner has a separate private console at [greeninvest-pakistan.vercel.app/owner/impact/](https://greeninvest-pakistan.vercel.app/owner/impact/). It requires a server-side owner token, never puts that token in a URL or browser storage, shows only real stored results, supports filters, and exports consenting anonymous feedback as CSV. Individual comments are never returned by the public dashboard.

## Developer source checkout

The simplest source-checkout command is:

```terminal
python -m greeninvest
```

This checks whether the web export is present and current, installs the locked
web packages on first use, rebuilds only when necessary, selects another local
port if 8000 is occupied, and opens the correct address automatically. Run it
from the current repository—not an older downloaded copy.

Docker remains the easiest isolated production-style option. It builds the
premium web interface and starts the calculation service together:

```terminal
docker build --pull -t greeninvest-pakistan:4.8.2 .
docker run --rm -p 8000:8000 greeninvest-pakistan:4.8.2
```

Open [http://localhost:8000](http://localhost:8000).

## Optional hosting and deployment

Hosting is not required for the Windows app. Operators who deliberately want a
shared browser deployment can use the optional hosted beta, Docker, or another
compatible platform. See the [deployment guide](docs/deployment.md) for those
operator-only instructions, privacy controls, limits, and verification steps.

For a source installation, use Python 3.12, Node.js 20 or newer, and pnpm 10.13.1.

### Windows Terminal or PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
corepack enable
corepack prepare pnpm@10.13.1 --activate
.\.venv\Scripts\python -m greeninvest
```

### Windows Command Prompt

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
corepack enable
corepack prepare pnpm@10.13.1 --activate
.venv\Scripts\python.exe -m greeninvest
```

### macOS or Linux Terminal

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
corepack enable
corepack prepare pnpm@10.13.1 --activate
.venv/bin/python -m greeninvest
```

## Before making a purchase

- Compare the estimate with a recent utility bill.
- Confirm current import tariffs, export settlement, taxes, and utility rules.
- Obtain a roof, shading, structural, and electrical survey.
- Ask for itemised equipment, installation scope, warranties, and exclusions.
- Confirm panel, inverter, battery, protection, and monitoring compatibility.
- Compare more than one installer proposal and keep the downloaded evidence.

## Project record and documentation

The repository keeps the development history and the material needed to understand, evaluate, run, and release the current project:

| Project material | Where to find it |
| --- | --- |
| Consumer overview and feature explanation | This README and [consumer decision contract](docs/consumer_decision_contract.md) |
| Product screenshots | [Screenshot index](docs/index.md#product-screens) |
| Methodology | [Screening methodology](docs/methodology.md) |
| Data-source documentation | [Data sources and provenance](docs/data-sources.md) |
| Assumptions | [Screening assumptions](docs/assumptions.md) |
| Known limitations | [Known limitations](docs/known-limitations.md) |
| Changelog and development history | [Changelog](CHANGELOG.md) and [engineering history](docs/archive/engineering-history.md) |
| Synthetic sample cases | [Sample cases](docs/sample-cases.md) |
| Windows release | [Public Windows download](https://github.com/mbax0009/GreenInvest-Pakistan/releases/latest/download/GreenInvest-Windows-x64.zip) |
| Live browser application | [Hosted beta](https://greeninvest-pakistan.vercel.app/) |
| Anonymous impact method | [Impact measurement and privacy](docs/impact-and-privacy.md) |

GitHub Pages can publish the repository documentation as a static project or portfolio site. It cannot run the Python calculation engine; see [GitHub Pages scope](docs/github-pages.md).

## Learn more

- [How the consumer decision works](docs/consumer_decision_contract.md)
- [Methodology](docs/methodology.md)
- [Data sources and provenance](docs/data-sources.md)
- [Assumptions](docs/assumptions.md)
- [Known limitations](docs/known-limitations.md)
- [Anonymous impact and privacy](docs/impact-and-privacy.md)
- [Privacy and security](SECURITY.md)
- [Deployment](docs/deployment.md)
- [Contributing](CONTRIBUTING.md)

## Availability

The complete application source is published at
[GreenInvest Pakistan](https://github.com/mbax0009/GreenInvest-Pakistan).
The existing use and distribution notice applies. No private deployment
settings, customer records or account credentials are part of this package.

---

<p align="center"><strong>GreenInvest Pakistan</strong><br>Clear solar decisions, with the assumptions left visible.</p>
