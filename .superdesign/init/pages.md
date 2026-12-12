# Route dependency trees

Refreshed 9 October 2026. Shared root: frontend/app/layout.tsx → ImpactSync; globals.css → studio.css → workspace.css. All public frontend routes export statically for the website and Windows bundle. Never upload engine internals or owner authentication code to a design service.

## /

frontend/app/page.tsx → Brand, HomeNavigation, Icons, HomeImpactSnapshot. Snapshot → impact-live, API client, public aggregate types. Homepage includes two journey gateways, product explanation, report preview, recorded impact, Windows download and utility-charge disclosure. The hero download cue links to #windows.

## /calculator/

frontend/app/calculator/page.tsx → Calculator (Suspense plus useful no-JavaScript fallback). Calculator → Brand, Icons, EquipmentPricing, DetailedAnalysis, ImpactFeedback, API client and public types. ResultCharts are lazy-loaded. Recommendation and quote journeys share the six chapters and complete engine. Each of the seven report chapters has its own reading pane; overview appears only in Recommendation. Sensitivity and Monte Carlo requests remain click-only.

## /impact/

frontend/app/impact/page.tsx → Brand, Icons, ImpactDashboard. Dashboard → API client, impact-live event contract, public aggregate types. Work evaluated and response distributions are separated; unavailable totals are not converted to zero.

## /owner/impact/

frontend/app/owner/impact/page.tsx → Brand, OwnerImpactDashboard. Private authentication and record access remain separate from public aggregates; exclude these internals from uploaded design context.
