# Energy-finance studio interface

Version 4.7.0 implementation review: 9 October 2026. Source verification and
release publication are separate gates; release assets must match the tagged source.

## Design decisions

The approved homepage and calculator designs are implemented in the shared Next.js
frontend, which is statically exported for both the website and Windows package.
Emil Kowalski's design-engineering principles informed the typography, restrained
motion, keyboard behavior and performance choices. The approved Superdesign
layouts informed the composition; preview-only controls, sample figures and CDN
scripts were not copied into production.

| Before | After | Why |
| --- | --- | --- |
| Generic dashboard-led introduction | Pine editorial homepage, solar composition and distinct recommendation/quote gateways | Explain the product before asking for data |
| Dense controls with inconsistent helper text | Local system sans, 16px inputs and 13–14px secondary text | Keep the technical depth legible |
| Three-stage form slab and competing input brief | Pine six-chapter guide, open ivory question workspace and dedicated editable review | Separate the decisions into a clear, focused sequence |
| Outer icon rail beside the chapter guide | One chapter menu for inputs, one contents menu for results | Avoid duplicate left navigation on desktop and mobile |
| Overview repeated above every technical tab | Seven-chapter report contents and focused reading pane, with configuration diagram and finance ledger on Recommendation | Put the decision first without crowding technical chapters |
| Average bill easily confused with a maximum | Average, peak-month outcome and target status together | Avoid implying that an unmet bill limit has passed |
| Full survey always expanded | Usefulness question first; all follow-ups appear after selection | Reduce initial visual load without removing questions |
| Continuous decorative progress orbit and minimum result delay | Restrained ivory progress screen, real engine status and elapsed time; immediate completed result | Avoid unnecessary rendering and waiting |
| Mobile evidence identifiers and tables could widen the page | Wrapping identifiers and independently scrolling tables | Preserve access to exact evidence on narrow screens |

## Preserved functionality

- Recommendation and installer-quote journeys, with in-place switching that keeps
  entered values and does not re-fetch metadata or restore an older result.
- Residential, commercial and industrial connections; seasonal monthly demand;
  bill targets, roof, budget, backup, future load and expert/import controls.
- Market average, five joint equipment price bands, individual component choices
  and manual pricing; recurring electricity-bill adjustments.
- All seven report sections: Recommendation, Compare plans, Battery & backup,
  Bills & energy, Risks, Sensitivity & Monte Carlo, Evidence & downloads.
- Detailed battery, financial, tariff, load and candidate evidence. Sensitivity
  and Monte Carlo remain explicit click-to-run actions.
- Existing downloads and saved-result persistence. A report export is also
  available at the top of the report.
- Anonymous completed-analysis recording, impact refresh and optional consented
  feedback. No missing metrics are presented as zero.

The Python calculation engine and its tariff/pricing datasets were not changed.
Existing Qt download handling, storage profile and packaging exclusions were not
changed. A new Windows binary must still be built before this interface reaches
installed users.

## Verification

- Production static build and TypeScript validation passed.
- Chromium public browser suite: ten tests passed; the private owner-dashboard
  test was skipped because owner credentials were not supplied for this run.
  The final-build suite includes immediate submission progress, protected active
  inputs and recovery from a failed request.
- A real local calculation reached the redesigned report. Browser regressions
  verify the seasonal average, hard bill-target submission, pricing choices,
  persisted result, report download, all detailed sections and click-only advanced
  analysis requests. Mocked advanced results test the presentation and activation
  contract, not the numerical correctness of the simulations.
- Calculator and report checks assert that no redundant icon rail is rendered
  and only one chapter navigation is present. Mobile chapter buttons support
  keyboard selection and move focus to the selected heading. The separate
  homepage menu retains keyboard/Escape behavior; journey switching is covered.
- All six input chapters passed rendering checks at 390px, 768px, 1024px and
  1440px. Quote entry and the impact page passed at 390px, 768px and 1440px;
  the homepage and all seven report chapters passed at 390px and 1440px.
  No horizontal document overflow, unloaded logos or visible body/helper/table
  text below 13px was found in the audited elements. Impact descriptions are
  at least 14px. The impact rendering fixture was synthetic, not public evidence.
- Non-JavaScript fallback remains useful. Reduced motion removes animation and
  movement; repeated step navigation has no entrance animation.
- Repository product screenshots were refreshed using synthetic inputs and real
  locally generated outputs. They are examples, not public impact evidence.

## Performance and release boundaries

No new package dependency, remote font, video, raster hero artwork or animation
library was introduced. The decorative solar composition is CSS. Charts retain
their existing lazy imports and impact totals retain viewport-triggered fetching.
Removing the artificial 500ms result delay does not change engine computation time;
no new engine-speed or total-RAM benchmark is claimed.

Publishing requires the normal private-source CI/merge and hosted deployment,
followed by a rebuilt, smoke-tested Windows package and public distribution update.
Do not describe the existing release ZIP as containing this interface until those
steps are complete.
