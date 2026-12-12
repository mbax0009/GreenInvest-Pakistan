# Publication readiness

Reviewed 24 August 2026.

## Recommendation

Keep this source repository private. The separate
[GreenInvest Pakistan public distribution](https://github.com/GreenInvest-Pakistan/GreenInvest-Pakistan)
repository is the public distribution channel for consumers.

The public repository can present the product professionally without exposing
the full calculation engine. It should contain:

- a concise consumer README and live-application link;
- synthetic desktop and mobile screenshots;
- privacy, support, security-reporting and known-limitations summaries;
- version history, release notes and SHA-256 checksums;
- the standalone Windows ZIP after its third-party licence obligations are
  satisfied; and
- no Python or TypeScript source, methodology implementation, pricing
  catalogue, Supabase migration, owner-console code or internal engineering
  history.

## Audit result

| Area | Status | Finding |
| --- | --- | --- |
| Current Git tree | Pass | No credential-shaped value was found by the repository scan. |
| Git history | Pass | All 61 reachable commits were scanned for common token, key and private-key patterns with no non-placeholder match. |
| Consumer data | Pass with policy | No tracked bill, saved plan, database or consumer export was found; issue templates prohibit personal data. |
| JavaScript dependencies | Pass | The production lockfile returned no known vulnerability in the 24 August 2026 registry audit. |
| Python dependencies | Fixed | The only direct-package advisory found affected development-only pytest 8.4.1; the repository now pins the fixed 9.0.3 release. |
| Repository metadata | Fixed | Description, hosted-product URL and focused topics are configured. |
| Source licensing | Decision required | No licence currently grants third parties permission to copy, modify or redistribute the original source. |
| Dataset attribution | Improved | Global Solar Atlas attribution and its CC BY 4.0 source are now documented; legacy retrieval dates remain unknown. |
| Windows redistribution | Prepared | The release build now collects licence files from the exact locked wheels and includes Python, Qt/PySide LGPL, Chromium, PyInstaller, corresponding-source and relinking notices. Formal legal review remains advisable before commercial-scale redistribution. |
| Impact integrity | Blocked | Anonymous impact submissions contain client-asserted totals and are not bound to a server-issued calculation receipt. |
| Public API surface | Improved | Interactive docs and `/openapi.json` are disabled in public mode. The hosted pages still need a tested Content Security Policy before a full public-source launch. |
| GitHub security | Partial | CI is green and Dependabot vulnerability alerts are enabled. Private-free-plan restrictions currently leave branch protection, secret scanning and code scanning unavailable or disabled. |

## Decision boundary

The public distribution repository contains documentation, screenshots, checksums
and compiled releases only. Publishing this complete source repository remains
inconsistent with preserving GreenInvest's model and methodology as
proprietary work.
