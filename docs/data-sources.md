# Data sources and provenance

GreenInvest separates bundled reference data, maintained assumptions, and consumer-provided evidence. Every calculation export includes independent model and data version identifiers so a result can be interpreted against the exact screening contract that produced it.

| Source | Repository location | Used for | Important boundary |
| --- | --- | --- | --- |
| Pakistan city solar reference | `data/city_pvout.csv` | City-level annual and monthly PV output screening | Not a site irradiance, shade, orientation, or roof survey |
| Equipment cost catalogue | `data/default_costs.csv` | Panels, inverters, batteries, balance-of-system and installation screening costs | Maintained estimates, not a live vendor feed or purchase quote |
| Dated equipment listings | `data/market_prices.json` | Five price bands, comparable-equipment averages and individual component choices | Observed 12 December 2026 from SolarPanelPrices.pk and SolarPrice.pk; listing prices, not guaranteed supply quotes |
| Cost source log | `data/sources_log.csv` | Provenance and review notes for cost evidence | Source age and market applicability must be reviewed |
| Model assumptions | `data/assumptions.csv` | Losses, degradation, finance, replacement and engineering defaults | Scenarios, not guaranteed future outcomes |
| Pakistan tariff schedule | `greeninvest/config/tariffs.py` and [`TARIFFS.md`](../TARIFFS.md) | Monthly slab rate and fixed grid charge | Official notification and utility/category applicability must be confirmed |
| Consumer inputs | Entered in the calculator | Use, bill, budget, roof, backup priorities and quote details | Accuracy depends on the evidence entered |

## Provenance controls

### Equipment market snapshot

See [Equipment pricing](EQUIPMENT-PRICING.md) for selection and averaging rules.
Each listing retains its source URL, observed snapshot date, capacity, unit and
eligibility decision. All 870 imported listings remain available in component
dropdowns; 426 are eligible for current grid-connected / LiFePO4 screening.
Unavailable, unspecified or incompatible equipment is labelled rather than
silently mixed into a different technology's performance model.

The app never scrapes vendors during a calculation. The reviewed snapshot is
bundled with the web API and Windows app. Saved configurations record its SHA-256
identity, and selected cost evidence records the listings and rate calculation.
Historical plans without new pricing fields retain the previous catalogue mode.

- The application hashes the city and cost files for calculation cache identity.
- The unified cost catalogue is validated before candidate pricing.
- Large-system price anchors are explicit in the catalogue. Interpolation,
  declared ranges and any boundary-curve use are labelled in the evidence;
  values beyond the published screening envelope remain unsupported.
- Generated evidence records model, tariff, solar-resource, cost-catalogue, assumption, and output-schema versions.
- Synthetic screenshots and sample cases never contain real account or address data.

## Global Solar Atlas attribution

The city-level solar reference contains values attributed to Global Solar
Atlas 2.0 and later GreenInvest regional interpolation. Global Solar Atlas
works are published under the Creative Commons Attribution 4.0 International
licence. Use the following attribution with redistributed copies of the solar
reference data:

> Data/information obtained from the Global Solar Atlas 2.0, a free,
> web-based application developed and operated by Solargis s.r.o. on behalf
> of the World Bank Group, utilizing Solargis data, with funding provided by
> the Energy Sector Management Assistance Program (ESMAP).

Source and licence information:
[Global Solar Atlas Pakistan downloads](https://globalsolaratlas.info/download/pakistan/)
and [Global Solar Atlas FAQ](https://www.globalsolaratlas.info/support/faq).
The repository's derived monthly screening profiles remain identified as
GreenInvest transformations rather than measured monthly observations.

## Large-system procurement scaling

The 27 August 2026 catalogue extension supplies explicit commercial and
industrial anchors through 4 MW solar, 100 MWh LiFePO4 storage, 4 MW PV-inverter
capacity and 6 MW battery-inverter capacity. Per-unit prices decline gradually
as capacity rises, reflecting plausible procurement and installation economies,
but the curve is deliberately capped: it does not assume that every added MW
receives the same discount. These maintained assumptions must be replaced with
project quotations before procurement.

See the [methodology](methodology.md), [pricing validation](pricing/validation.md), [tariff assumptions](../TARIFFS.md), and [known limitations](known-limitations.md) for interpretation.
