# Performance and memory

Updated 24 August 2026 after the Next.js/FastAPI migration, bounded-memory API
work, lightweight architecture pruning, and Windows desktop packaging.

These are local screening measurements, not hosted service-level guarantees. Runtime varies with hardware, Python version, input requirements, and the candidate universe.

## December 2026 checks

The 4.8 calculator requests only the observation time, snapshot ID and five
price bands by default. In the 12 December snapshot this was 301 bytes of
compact JSON compared with 318,801 bytes for all 870 products, before
compression. The full list loads on individual component selection.

A local 800 kWh/month household run with average equipment prices generated
10,176 combinations and fully evaluated 1,272. The decision, chosen capacity,
cost, bills and energy flows matched the pre-optimization run. The reference
rate cache is bounded and contains public price aggregates only. Timing varies
with competing processes and hardware.

## Architecture

- The homepage is a static export and performs no recommendation calculation.
- The calculator JavaScript loads only after a journey is selected; result charts are loaded only when results exist.
- FastAPI uses one calculation worker by default, a bounded active queue, and no database.
- Identical in-flight requests are coalesced and a small TTL cache serves recent exact repeats.
- The hosted and desktop runtimes use the lean memory profile: one completed
  result and one exact-result cache entry are retained, and an earlier result is
  released before a different calculation begins.
- Reference data and pricing fingerprints are loaded lazily and retained in small bounded caches.
- Candidate search stores compact summaries and retains full evaluations only for authoritative, diagnostic, and comparison roles.
- Dispatch-equivalent inverter options are removed only when a full-horizon dominance signature proves that the lower-cost option cannot be worse.
- Monthly slab selection is a constant-time lookup across eight immutable tariff rows.
- Inverter dominance screening resolves only the lightweight architecture and
  equipment ratings first; full immutable plan models are built only for
  surviving candidates.
- The Windows release excludes unused Qt QML, 3D, Charts, Graphs, multimedia,
  debug DevTools, and non-English browser-locale assets while retaining the
  WebEngine dependencies proven necessary by the packaged smoke test.
- Monte Carlo keeps one table of completed runs instead of a second duplicate
  sampled-input list. The interface receives 20 preview rows while the complete
  run and sampled-input CSV downloads remain available on demand.

## Current measured reference run

| Measure | Result |
| --- | ---: |
| Pre-change 800-unit cold recommendation | 15.195 s |
| Optimised 800-unit cold recommendation | 10.182 s |
| Packaged desktop 800-unit recommendation | 10.72 s |
| Source cold-run improvement | 33.0% |
| Candidate plans screened | 1,272 |
| Repeated identical request | Served from the bounded recent-result cache |
| Local Chromium consumer suite | Approximately 1 minute, including a real backup calculation |
| Windows ZIP before package slimming | Approximately 237 MB |
| Current Windows ZIP | 151.5 MiB (158.8 MB) |
| Expanded Windows app before package slimming | Approximately 607 MB |
| Current expanded Windows app | 373.2 MiB (391.3 MB) |
| Standalone UI peak working set | 309.9 MiB across the measured process tree |
| Standalone default calculation peak working set | 114.2 MiB |

These comparison runs used the same Lahore household configuration, an exact
800 kWh monthly average, and the same Windows workspace. January remained 592
kWh and July 1,136 kWh, preserving the lower-winter and higher-summer profile.
They are evidence of relative improvement, not a promise for every computer or
configuration. Release CI uses Python 3.12; the desktop package uses Python
3.13 because Python 3.14 is outside the declared application range
(`>=3.11,<3.14`).

## Validation observed in this workspace

- 378 Python tests passed, including tariff, pricing, saved-plan,
  candidate-search, public-mode, API, research tooling, memory-profile, and
  legacy compatibility coverage.
- Six Edge public journeys passed, including the homepage, real guided recommendation, seasonal-use shaping, mandatory bill target, result persistence, city search, non-JavaScript fallback, and mobile quote navigation.
- Ruff, TypeScript, the static production build, isolated hash-locked Windows
  build, Explorer extraction, packaged UI smoke, and a real packaged
  recommendation calculation passed.
- GitHub Actions passed Python quality/application tests, the Chromium journey, and the production container check.
- Key interface contrast pairs remain at or above the documented accessible targets.

Docker was not installed in the local validation environment. The successful GitHub production-container job is therefore the authoritative container check for this revision.

## Performance guardrails

- Do not add a process-global cache of `AnalysisBundle` or complete candidate evaluations.
- Keep cache keys tied to configuration and version identities.
- Keep job, result, and reference caches bounded and time-limited.
- Keep one calculation worker unless capacity tests prove the host can safely support more.
- Retain only decision-relevant full evaluations.
- Make optional sensitivity and uncertainty analysis explicit user actions.
- Benchmark calculation changes with the same input configuration and environment.
- Report process RSS separately from `tracemalloc` when both are available.
