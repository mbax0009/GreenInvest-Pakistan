# GreenInvest Design System — Premium energy-finance studio

Updated 9 October 2026 using Emil Kowalski's design-engineering principles. The current composition and acceptance criteria are in `redesign-brief.md`; those supersede older layout examples below. Retain the brand palette, replace decorative excess with readable, purposeful product design.

## Product context

GreenInvest Pakistan is a high-trust consumer solar decision system. It converts electricity use, current and desired bills, budget, roof constraints, future loads, and outage needs into one clear recommendation covering solar, storage, inverter capacity, expected cost, future bill, and the reasoning behind the answer.

The complete journey has three distinct surfaces:

1. A cinematic public homepage that builds confidence and explains the value.
2. A focused two-choice gateway: **Recommend my solar system** or **Check an installer quote**.
3. A guided calculator and evidence workspace with one chapter navigation menu at a time.

## Design direction

**Solar Nocturne** — an editorial, luxurious climate-finance product with the energy of a modern architecture studio. It should feel original and unmistakably GreenInvest, never like a generic analytics dashboard.

- Near-black pine creates cinematic depth and financial credibility.
- Mineral ivory makes long-form calculation calm and tactile.
- Sharp energy-lime is used as a precise highlight, never as a flood fill.
- Saturated emerald carries primary actions and positive decisions.
- Solar amber introduces warmth and marks uncertainty or attention.
- Deep teal differentiates informational evidence and chart series.
- Coral-red is reserved for genuine risk, failure, or destructive actions.
- Layouts use oversized editorial typography, deliberate asymmetry, generous negative space, fine rules, and restrained ambient gradients.
- Decorative solar motifs must be made with lightweight CSS geometry: orbital rings, horizon arcs, panel-grid lines, and soft radial light. Avoid stock dashboard illustrations.
- No purple, blue-purple, neon cyan, generic SaaS gradients, glassmorphism overload, or excessive card grids.

## Core principles

1. **Journey before dashboard** — welcome the consumer, let them choose intent, then reveal calculation depth.
2. **Decision first** — the verdict, configuration, cost, bill outcome, and next action dominate result pages.
3. **Evidence without intimidation** — explain technical reasoning in plain language and disclose detail progressively.
4. **Truthful progress** — show real named stages and measured candidate progress; never invent percentages, completion claims, time estimates, or cancellation.
5. **Premium restraint** — one dominant visual gesture per viewport, strong typography, minimal borders, and carefully controlled accent color.
6. **Responsive by construction** — hover interactions always have keyboard-focus and touch-menu equivalents.
7. **Accessible** — WCAG AA contrast, visible focus, semantic status labels, non-color cues, and reduced-motion support.

## Colour tokens

### Foundation

- Ink: `#10251F`
- Ink soft: `#29443B`
- Muted: `#61746B`
- Canvas: `#F3F1E8`
- Canvas warm: `#F8F6F0`
- Surface: `#FFFEFA`
- Surface soft: `#EEF5EF`
- Night pine: `#071F1A`
- Forest: `#0B3329`
- Forest lifted: `#123D33`

### Brand and semantic accents

- Emerald: `#0E7658`
- Emerald bright: `#19B47C`
- Energy lime: `#B7F34A`
- Energy light: `#E8FF8A`
- Solar amber: `#F3C969`
- Solar soft: `#FFF2CB`
- Evidence teal: `#1A7782`
- Evidence soft: `#DAF1F1`
- Risk coral: `#B84C43`
- Risk soft: `#F9E4E0`
- Border: `#CFD9D1`
- Border strong: `#A8BBB0`

### Approved pairings

- Mineral ivory `#F3F1E8` with ink `#10251F`: high-contrast long-form reading.
- Night pine `#071F1A` with energy lime `#B7F34A`: signature hero and navigation pairing.
- Emerald `#0E7658` with white: primary action pairing.
- Forest lifted `#123D33` with white: dark-card text pairing.
- Solar amber `#F3C969` with ink: warning and attention pairing.
- Evidence teal `#1A7782` with white: informational action pairing.
- Risk coral `#B84C43` with white: risk and destructive action pairing.

## Typography

Use local system fonts only: `Aptos, Inter, Segoe UI, Arial, sans-serif`.

- Homepage hero: 64–92 px desktop, 44–58 px tablet, 38–46 px mobile; 850–900 weight; very tight tracking.
- Calculator journey heading: 40–56 px desktop; 800–850 weight.
- Page title: 26–34 px; 800–850 weight.
- Section title: 22–30 px; 800 weight.
- Metric value: 22–34 px; 800–850 weight.
- Body: 15–18 px; 1.5–1.65 line height.
- Eyebrows and evidence metadata: 13–14 px system sans, sentence case, natural tracking. No tiny robotic monospace labels.
- Keep body line length between 52 and 72 characters where practical.

## Spacing, shape, and elevation

- Base spacing unit: 4 px.
- Primary rhythm: 8, 12, 16, 24, 32, 48, 64, 96 px.
- Input radius: 12 px.
- Standard card radius: 18 px.
- Feature card radius: 24 px.
- Hero/choice surface radius: 30–36 px.
- Use fine one-pixel borders and broad, low-opacity shadows.
- Dark hero surfaces may use inset hairlines and soft ambient light, but never blurry glass panels stacked everywhere.

## Surface architecture

### Homepage

- No calculator sidebar.
- Full-bleed night-pine editorial hero, ivory oversized typography, one restrained solar-gold accent and an architectural energy-to-decision composition. Follow with mineral-ivory product chapters; avoid giant empty regions and repetitive card grids.
- Compact top navigation with the real logo, “How it works”, “Project impact”, and a primary CTA. Do not expose private methodology.
- Oversized promise: GreenInvest answers whether to install, what to install, expected cost, future bill, and why.
- Use one dominant asymmetrical composition, not a centered template hero.
- Trust statements must be factual: Pakistan-specific screening, transparent assumptions, editable market data, and not an installer design.

### Decision gateway

- No sidebar.
- Two large, highly differentiated intent cards with equal visual status.
- Recommendation card uses emerald/energy-lime cues.
- Quote-check card uses evidence-teal/solar-amber cues.
- Each card clearly states required inputs and returned answers.
- Selection enters the same calculator with the chosen mode preselected.

### Calculator shell

- One pine chapter guide for inputs; one contents index for results. Do not render a second icon rail.
- Direct chapter buttons support keyboard and touch; mobile input chapters form a numbered strip.
- The brand links home and the footer links public impact.
- Main canvas uses mineral ivory, strong editorial headings, and warm-white form surfaces.

### Guided input flow

- Six chapters: Your property, Electricity use, Bill goal, Design limits, Equipment pricing, Review & calculate.
- Preserve every real existing field and calculation mode.
- High-signal fields remain visible; advanced assumptions, quote evidence, detailed appliances, and saved plans use progressive disclosure.
- A pine chapter guide sits beside an open ivory question workspace. A dedicated final review summarizes actual inputs with per-chapter Edit actions; there is no competing sticky brief.
- Primary calculation action is emerald with a precise lime energy indicator.

### Calculation progress

- Full-screen mineral-ivory progress surface with a restrained solar mark and truthful live engine status.
- Show real stage names from the calculation service.
- Show determinate candidate-grid progress only when the engine reports it.
- Show elapsed time as measured, never predicted.
- No fake cancel button because the current synchronous calculation cannot safely cancel.

### Results

- Positive verdict: night pine to emerald, with energy-lime highlights.
- Conditional verdict: deep warm forest with solar-amber.
- Negative/no-feasible verdict: dark oxblood/forest with risk coral.
- Lead with verdict, exact configuration, total cost, expected bill, and recommended next step.
- Seven-chapter report contents sit beside a focused reading pane. The overview belongs only to Recommendation; battery, bills, comparisons, risks, advanced analysis and downloads each have their own composed surface. Component evidence expands through native details controls.
- Evidence cards use subtle semantic edge rules rather than loud fills.

### Charts

- Warm-white plotting area and minimal mineral grid lines.
- Series order: emerald, evidence teal, solar amber, risk coral, ink.
- Direct labels when possible; horizontal legends otherwise.
- No decorative charts or visualized fake precision.

## Motion

- Hover/focus transitions: 160–240 ms with restrained ease curves.
- Chapter selection is immediate, with heading focus and no entrance animation.
- No continuous decorative animation, backdrop blur, parallax or heavy animation dependency. Animate transform/opacity only when it explains a state change, never repeated keyboard actions.
- Cards can lift by at most two pixels.
- Respect `prefers-reduced-motion` and disable decorative animation.

## Content style

- Direct, calm, and intelligent.
- Use “What this means”, “Why this answer”, and “Next step”.
- Avoid sales hype, fake urgency, and engineering jargon without explanation.
- Do not invent testimonials, customer counts, ratings, savings claims, partners, badges, or certifications.
