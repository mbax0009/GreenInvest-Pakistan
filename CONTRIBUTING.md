# Contributing to GreenInvest

GreenInvest accepts focused, evidence-backed contributions that improve consumer clarity, calculation integrity, accessibility, performance, testability, privacy, or deployment safety.

By participating, you agree to the [community standards](CODE_OF_CONDUCT.md). Never submit personal electricity bills, addresses, account identifiers, installer documents, saved plans, or credentials.

## Development setup

Python 3.12 is the reference environment. Node.js 20 or newer and pnpm 10.13.1 are required for the web interface.

### Windows Terminal or PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
corepack enable
corepack prepare pnpm@10.13.1 --activate
.\.venv\Scripts\python -m greeninvest
```

### Windows Command Prompt

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
corepack enable
corepack prepare pnpm@10.13.1 --activate
.venv\Scripts\python.exe -m greeninvest
```

### macOS or Linux Terminal

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt
corepack enable
corepack prepare pnpm@10.13.1 --activate
.venv/bin/python -m greeninvest
```

For live interface work, run `pnpm dev` in one terminal and the API in another.
For the production-style local site, `python -m greeninvest` owns the complete
build-and-serve path and prints the exact address it selected.

## Contribution principles

- Keep the consumer verdict separate from backend candidate enumeration.
- Make assumptions visible and version material model or data changes.
- Preserve billing, energy, finance, and saved-plan reconciliation identities.
- Use authoritative primary sources for tariff, regulatory, technical, and safety claims.
- Keep the screening boundary explicit; never imply final engineering approval.
- Preserve manual flat, progressive-tier, time-of-use, minimum-bill, and export-settlement paths when changing tariffs.
- Keep caches bounded and avoid retaining consumer inputs beyond the documented temporary lifecycle.
- Use synthetic fixtures and redact screenshots.

## Interface changes

Follow [`.superdesign/design-system.md`](.superdesign/design-system.md). Production pages and components live under `frontend/`; the legacy Streamlit interface under `greeninvest/ui/` should not define the v4 public experience.

Check desktop and mobile layouts, keyboard focus, reduced motion, loading states, hover/focus rail behavior, disabled controls, readable error messages, and WCAG contrast. Consumer wording must address ordinary users rather than repository owners or maintainers.

Update active documentation and synthetic screenshots whenever a public route,
journey, result section, command, environment variable, privacy boundary, or
calculation assumption changes. Historical records under `docs/archive/` are
snapshots and must not be rewritten as current product guidance.

## Calculation and performance changes

Performance work must preserve the exact candidate contract or provide mathematical proof and regression coverage for any pruning. Compare representative recommendation values before and after changes, and run tariff lifecycle, billing reconciliation, candidate-search, and saved-plan integrity tests.

Do not trade correctness for a cosmetic loading-time claim. Progress states must use real engine stages and must not show invented percentages or finish-time estimates.

## Pricing and tariff changes

Pricing changes belong in `data/default_costs.csv` and must preserve stable record IDs, source labels, effective dates, and schema validation. Tariff changes require:

- an explicit slab or progressive-block interpretation;
- boundary tests and fixed-charge treatment;
- clear tax and adjustment exclusions;
- source and effective-date disclosure; and
- lifecycle and manual-override compatibility checks.

## Quality gate

```bash
python -m compileall -q app.py calculator.py greeninvest tests
python -m ruff check .
python -m ruff format --check .
python -m mypy greeninvest
python -m pytest -q
pnpm lint:web
pnpm build
pnpm test:browser --project=chromium
pnpm capture:docs
docker build -t greeninvest-pakistan:check .
```

The documentation capture requires a built frontend and a running v4 server at
`http://127.0.0.1:8000`. It uses synthetic inputs only. Run the optional
Streamlit compatibility tests whenever shared model contracts or legacy files
change; Streamlit is not the public production runtime.

## Pull requests

Keep pull requests narrow. Explain the consumer outcome, evidence, model or data impact, privacy review, performance effect, and verification performed. Interface changes should include synthetic-data screenshots; calculation changes should include exact boundary and reconciliation tests.

Generated outputs, environments, browser artifacts, logs, secrets, and personal data must never be committed.
