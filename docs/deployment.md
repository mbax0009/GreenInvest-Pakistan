# Deployment guide

GreenInvest v4 combines a statically exported Next.js interface with a lean
FastAPI calculation service. The bundled Pakistan reference data stays in
Python; the standard deployment needs no consumer account, database, WebSocket,
or external calculation API.

Ordinary Windows users should download the portable desktop package from the
official GitHub release. The hosted sections below are optional operator
guidance, not a requirement for using GreenInvest.

## Hosted web shape

- `frontend/out/` is copied into Vercel's `public/` directory during a build.
- The homepage, calculator, scripts, styles, and chart code are served by the
  global CDN, so opening the site does not wait for Python to start.
- `src.index:app` exposes the existing FastAPI service as one Python function.
- The function runs in Mumbai (`bom1`) to keep regional latency low for
  visitors in Pakistan.
- Serverless deployments calculate in one request. Docker and local deployments
  retain the background-job endpoint and progress polling.
- Recent exact results remain small, bounded, temporary in-memory entries. No
  consumer profile or server-side saved-plan database is created.

The old Streamlit interface remains an optional legacy development surface. It
is not part of the public runtime or Vercel upload.

## Portable Windows desktop edition

The desktop edition packages the same Next.js interface and FastAPI calculation
engine into a native Qt WebEngine window. It binds only to a randomly chosen
loopback port, stops the private service when the window closes, uses one
calculation worker, and keeps the job and result caches deliberately small.

Build it on 64-bit Windows with Python 3.13, Node.js 20 or newer, and pnpm:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-windows.ps1
```

The build script creates a clean temporary Python environment and installs the
complete Windows/Python 3.13 dependency graph from `pylock.desktop.toml`, where
every resolved wheel is pinned by URL and SHA-256. It verifies the required Qt
runtime, rejects unused development assets, creates the ZIP, and removes the
temporary environment when the build ends.

The reproducible outputs are:

- `dist/GreenInvest/GreenInvest.exe` for local testing;
- `dist/GreenInvest-Windows-x64.zip` for standalone portable distribution,
  including its pinned x64 Qt WebEngine desktop runtime.

Distribute the complete ZIP, not the executable by itself. The extracted
`_internal` folder is required. No separate Python, Node.js, .NET, browser, or
WebView2 installation is needed. Preview builds are not code-signed and can
therefore trigger SmartScreen.

The desktop package needs no hosted calculation service and continues to
calculate without internet access. It does not turn a computer into a public
server and is not a phone distribution format. Its named Qt profile keeps the
latest draft and completed analysis in per-user application data between
restarts, uses a bounded 32 MiB disk cache, and does not persist authentication
cookies. Browser-generated reports and evidence files are accepted into the
consumer's Downloads folder without overwriting an existing file.

## Optional hosted beta: Vercel Hobby

Current production site:
[greeninvest-pakistan.vercel.app](https://greeninvest-pakistan.vercel.app/).

The free Hobby plan has no billing cycle and is limited to personal,
non-commercial use. If included usage is exhausted, the project can pause until
the allowance resets; it does not automatically become paid usage. Upgrading is
a separate action that asks for payment details.

Use the Vercel CLI from a validated checkout. This keeps the hosting project independent of Git integration and uploads
only files allowed by `.vercelignore`.

```terminal
pnpm dlx vercel@latest login
pnpm dlx vercel@latest --prod
```

On the first deployment:

1. Sign in with the account that should own the Vercel project.
2. Select the personal account as the deployment scope.
3. Create a new project named `greeninvest-pakistan`.
4. Use the current repository directory and keep the detected settings.
5. Open the assigned `vercel.app` address when deployment succeeds.

Future validated releases use `pnpm dlx vercel@latest --prod` again. The local
`.vercel/` link is intentionally ignored by Git and does not change repository
ownership or visibility.

### Vercel build contract

`vercel.json` pins FastAPI, the Mumbai region, public-safe environment values,
security headers, a 300-second Fluid Compute ceiling, and the static export build.
`.python-version` pins Python 3.12. `scripts/prepare-vercel-public.mjs`
replaces only the generated root `public/` directory after verifying that
`frontend/out/index.html` exists.

The Python function bundle explicitly includes `data/**` and excludes the
legacy interface, tests, documentation, browser assets, and generated outputs.
The main runtime still uses one calculation worker and small caches to minimise
memory.

### Enable central feedback delivery

The hosted interface can send consenting anonymous feedback to the owner without collecting names or contact details. The database is optional; calculations still work when it is absent.

1. Create a private Supabase project controlled by the GreenInvest owner.
2. Open its SQL editor and run `supabase/migrations/20260812000000_greeninvest_impact.sql` from this repository.
3. Create a server-side Supabase secret key and a separate long random owner token.
4. Add these encrypted server environment variables to the production deployment:

   - `GREENINVEST_IMPACT_SUPABASE_URL`
   - `GREENINVEST_IMPACT_SUPABASE_SECRET_KEY`
   - `GREENINVEST_IMPACT_OWNER_TOKEN`
   - `GREENINVEST_IMPACT_HASH_SALT`

5. Redeploy, submit one consenting test response, and confirm it appears at `/owner/impact/`.
6. Delete the test response before opening a real pilot if it should not count.

Use a current `sb_secret_...` key only on the server. Never create a `NEXT_PUBLIC_` copy, put a secret in `vercel.json`, paste it into a screenshot, or send the owner token in a URL. The checked-in migration enables row-level security, revokes browser-role access, and grants only the server role access to the impact functions.

Official Windows releases v4.2.1 and newer use `https://greeninvest-pakistan.vercel.app` as their central receiver. For an operator-built Windows release, set `GREENINVEST_IMPACT_RECEIVER_URL` to the HTTPS root of its centrally configured GreenInvest deployment, or set it to an empty value to keep all impact data local. Calculations remain fully local; only the documented minimal impact event and a consenting feedback response are forwarded while online.

## Docker or another container host

```terminal
docker build --pull -t greeninvest-pakistan:4.2.2 .
docker run --rm -p 8000:8000 greeninvest-pakistan:4.2.2
```

Verify:

- application: `http://HOST:8000/`
- health: `http://HOST:8000/api/health`
- calculator: `http://HOST:8000/calculator/`

The multi-stage image builds the web interface, installs only the lean Python
runtime, runs as a non-root user, exposes port 8000, disables API documentation
in public mode, and includes a health check.

## Build and run without Docker

Use Python 3.12, Node.js 20 or newer, and pnpm 10.13.1.

For an ordinary local source checkout, use the guarded launcher after installing
the Python requirements and enabling Corepack:

```terminal
python -m greeninvest
```

It prepares a missing or stale frontend export, avoids an unrelated process on
port 8000, and opens the selected local address. Production operators can retain
the explicit build and Uvicorn command below for fixed-port deployments.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
corepack enable
corepack prepare pnpm@10.13.1 --activate
pnpm install --frozen-lockfile
pnpm build
GREENINVEST_PUBLIC_MODE=1 .venv/bin/python -m uvicorn greeninvest.api.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log
```

On Windows PowerShell, set `$env:GREENINVEST_PUBLIC_MODE = "1"` first and use
`.\.venv\Scripts\python`.

On Windows Command Prompt:

```bat
set GREENINVEST_PUBLIC_MODE=1
.venv\Scripts\python.exe -m uvicorn greeninvest.api.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log
```

## Environment controls

| Variable | Default | Purpose |
| --- | ---: | --- |
| `GREENINVEST_PUBLIC_MODE` | unset | Set to `1` on shared deployments to hide interactive API docs and retain public-safe behaviour |
| `GREENINVEST_SERVERLESS` | `0` | Set to `1` on stateless hosts so the browser uses one-request calculations |
| `GREENINVEST_MEMORY_PROFILE` | `balanced` | Set to `lean` for a single-user desktop or memory-constrained hosted function; retains one recent completed result and uses smaller reference caches without removing calculations or downloads |
| `GREENINVEST_CALCULATION_WORKERS` | `1` | Background calculation threads; restricted to 1-2 to prevent memory spikes |
| `GREENINVEST_MAX_COMPLETED_JOBS` | `3` (`1` in lean mode) | Maximum completed or failed job records kept in memory |
| `GREENINVEST_MAX_RESULT_CACHE` | `2` (`1` in lean mode) | Maximum recent exact results cached for instant repeat requests |
| `GREENINVEST_MAX_ACTIVE_JOBS` | `4` | Maximum queued or running background calculations before new work is asked to retry |
| `GREENINVEST_JOB_TTL_SECONDS` | `1800` | Lifetime of completed job records |
| `GREENINVEST_RESULT_TTL_SECONDS` | `3600` | Lifetime of recent result-cache entries |
| `GREENINVEST_IMPACT_COLLECTION` | `1` | Set to `0` to disable anonymous analysis and feedback collection |
| `GREENINVEST_IMPACT_DB_PATH` | platform local-data path | SQLite file on a durable volume; ignored by default on stateless functions |
| `GREENINVEST_IMPACT_HASH_SALT` | local development value | Deployment-specific secret used before hashing random session and analysis tokens |
| `GREENINVEST_IMPACT_MINIMUM_FEEDBACK_SAMPLE` | `10` | Minimum consenting feedback responses before a public percentage appears |
| `GREENINVEST_IMPACT_SUPABASE_URL` | unset | HTTPS project URL for private central impact storage |
| `GREENINVEST_IMPACT_SUPABASE_SECRET_KEY` | unset | Server-only secret key for central impact writes and owner reads |
| `GREENINVEST_IMPACT_OWNER_TOKEN` | unset | Long random secret required by the private owner dashboard and CSV export |
| `GREENINVEST_IMPACT_RECEIVER_URL` | official receiver in the Windows app; unset elsewhere | Optional HTTPS GreenInvest service that receives minimal events from local or desktop editions |

The official Vercel and Windows configurations select the lean profile, one
calculation worker, one completed result, and one exact-result cache entry.
Optional sensitivity and Monte Carlo work still runs only when requested, and
the full downloadable CSVs remain intact.

Do not enable serverless mode for the ordinary Uvicorn or Docker deployment;
its background endpoint provides more detailed live engine stages there.

## Data and privacy

Reference datasets under `data/` are bundled read-only. Consumer drafts and the
latest completed result remain in device-local browser storage. A submitted
configuration is held only for the request and in a small temporary
process-memory cache; a function restart clears the server cache but not the
consumer's device copy. Downloaded plans stay on the consumer's device.

Hosted stateless deployments can retain minimal anonymous impact records in the
private central tables described above. Long-running local and container
deployments can instead use SQLite on a durable, access-controlled volume.
Set a deployment-specific hash salt, define a retention policy, and back up only
when required. Windows defaults to `%LOCALAPPDATA%/GreenInvest/impact-v1.sqlite3`.
The aggregate `/api/impact/summary` endpoint never exposes individual events or
comments. Individual consenting responses require the protected owner endpoint. See
[anonymous impact measurement and privacy](impact-and-privacy.md).

Do not log request bodies. They can contain household consumption, budgets,
equipment proposals, and backup needs. Do not place real bills, account details,
addresses, or saved plans in images, test fixtures, issues, or deployment logs.

## Production checklist

- Deploy the exact revision that passed all repository checks.
- Verify `/api/health`, the homepage, both calculator journeys, and one complete
  calculation at the production address.
- Verify downloads, roof-limit behaviour, mobile layout, keyboard focus, and the
  additional-charge notice.
- Confirm the current tariff schedule and equipment evidence before launch.
- Watch the first real calculation for duration and memory use.
- Apply dependency updates only after the complete quality gate passes.
- Confirm central feedback with one consenting test, verify the public dashboard contains aggregates only, and confirm `/owner/impact/` rejects an incorrect token.

## Troubleshooting

- If the homepage is missing, run `pnpm build` and
  `node scripts/prepare-vercel-public.mjs`; confirm `public/index.html` exists.
- If metadata fails, confirm `data/city_pvout.csv` and
  `data/default_costs.csv` are present in the function bundle.
- If a calculation reaches the 300-second function ceiling, reduce the submitted
  expert search space or move the production service to a long-running
  container host.
- If a Hobby allowance is exhausted, wait for the free allowance to reset or
  deliberately select a paid production host.
