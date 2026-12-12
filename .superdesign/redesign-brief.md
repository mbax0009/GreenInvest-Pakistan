# GreenInvest — Premium energy-finance studio

Redesign brief applying Emil Kowalski's design-engineering skill, reviewed 9 October 2026.

## Purpose and scope

One consumer frontend shared by the hosted site and standalone Windows app. Make solar choices understandable without hiding functionality. Keep both recommendation and installer-quote journeys, commercial/industrial inputs, five equipment price tiers, individual product selection, recurring bill adjustments, seasonal usage, constrained targets, detailed battery evidence, comparison, bills, risk, on-demand sensitivity/Monte Carlo, downloads, saved plans and anonymous impact/feedback.

## Art direction

Forest ink #10251F, deep pine #071F1A, ivory #F3F1E8, white #FFFEFA, emerald #0E7658, restrained energy-lime #B7F34A and solar gold #F3C969. Teal #1A7782 supports quote checks; coral #B84C43 only genuine risk. Real supplied logo must appear unchanged in identity positions; never invent GI placeholders.

User selected the premium energy-finance studio direction after finding the previous refresh insufficient. Recompose the entire experience, not merely colours, cards or spacing. The earlier three-stage form was rejected. The implemented workspace now has six real chapters: Your property, Electricity use, Bill goal, Design limits, Equipment pricing, Review & calculate. Preserve the homepage and calculator draft IDs and their history.

Homepage: a full-bleed pine masthead/hero with a large, carefully wrapped statement, restrained solar-gold accent and an architectural solar-to-decision composition, then an ivory two-journey gateway. Do not repeat the same CTA/cards in every section. Use a mix of editorial rules, horizontal product chapters and a composed report preview instead of an endless grid. Explain how usage becomes a system, then a bill, then a decision. Provide a compact factual impact ledger with em dashes until loaded, a Windows/download treatment, an understated tariff disclosure and useful footer. No fake customer counts, awards, testimonials or savings. Any example report must be explicitly marked illustrative next to its figures.

Calculator/app: a pine chapter guide beside an open ivory question workspace, not a dashboard card and sticky brief. Six independently navigable chapters separate connection, usage, bill goal, constraints, equipment and final review. The review groups actual inputs and offers an Edit action for each chapter. Remove the redundant outer icon rail: the chapter guide or report contents must be the only left navigation. On phones the chapter guide becomes a compact numbered navigation strip. Keep both journeys; quote selection reveals the full quote section. Preserve all property categories, connection fields, seasonality, bill targets, appliance evidence, roof, budget, backup, five price bands, market average and individual/manual pricing. Expert overrides, saved/imported plans and future load remain progressively disclosed. The Windows download cue is visible in the homepage hero and directs to the full download chapter.

Results: a prominent explicitly labelled example-report entry previews a decision-first report, not a fake calculation. Verdict and next action lead, then an equipment specification strip, a cost-versus-bill composition, concise reasons and next checks. All seven existing report sections remain: Recommendation, Compare plans, Battery & backup, Bills & energy, Risks, Sensitivity & Monte Carlo, Evidence & downloads. Each should have designed content reachable in the prototype. Separate battery financial value from backup duration. Compare primary, financial, backup, combined, closest non-compliant and lowest-bill roles; diagnostic plans must not appear recommended. Monthly billing exposes average AND peak and target status, plus additional utility charges. Simulations remain explicit on-demand actions, never auto-run. Preview buttons must honestly explain that real calculations/exports need the actual application. Show consent-based optional feedback and aggregate impact access. Do not remove controls or simplify the actual model.

## Typography and craft

Local system sans: Aptos, Inter if locally present, Segoe UI, Arial. No downloaded fonts, mono metadata or robotic letterspacing. Body 16px/1.6; helper and secondary labels 13–14px; controls 15–16px; section headings 28–40px; hero 60–76px desktop and 40–48px mobile. Avoid text smaller than 12px and long all-caps labels. Titles balanced, paragraphs comfortably bounded. AA contrast, visible focus, semantic labels and 44px touch targets.

## Motion and performance

Follow Emil's purpose/frequency framework. No animation on keyboard navigation or repeated step changes; no continuous ambient orbit, blur, parallax or heavy animation library. Press feedback scale .98, pointer hover at most 2px, explicit transform/opacity transitions 120–200ms with cubic-bezier(.23,1,.32,1). Hover only fine pointers, reduced-motion removes movement. Preserve the existing one-time real metric count-up and never animate missing values from fake zero. Content must remain immediately usable without entrance-animation delays.

## Truthfulness and delivery

Actual utility bills can include taxes and adjustments; describe this clearly without intimidating copy. Values in design previews are placeholders marked 'Illustrative preview' or shown as em dashes; only production APIs provide real impact totals. Do not expose private implementation/methodology. No additional recurring requests, large assets or dependencies. Redesign must survive narrow phone widths, long labels and the standalone Qt browser.

## Review acceptance

All calculation/quote modes and export controls retained; no horizontal page overflow at 390px; keyboard/focus access to chapters and forms; no animation for reduced motion; no huge re-rendering loop; logo visible; initial missing metrics shown as em dash/skeleton; no invented impact evidence. Source changes only after user approves the design preview.
