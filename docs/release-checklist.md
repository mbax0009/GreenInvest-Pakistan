# Public release checklist

## Choose the publication model first

The current repository contains the complete calculation engine, ranking
rules, pricing catalogue, methodology, database migration, owner-console
implementation, tests, and development history. Making this repository public
therefore publishes enough material to study and recreate the product.

For a consumer-facing public GitHub presence while keeping the engine
proprietary, use a separate public distribution repository. It should contain
the consumer README, synthetic screenshots, changelog, privacy and support
information, release checksums, and the Windows package. Keep this source
repository private.

Only make this source repository public after the owner intentionally accepts
that GitHub users may view and fork every committed revision and after every
item in the full-source checklist below is complete.

### Required before publishing this full source repository

- [ ] Confirm that publishing the model, methodology, pricing logic, data and
  history is an intentional intellectual-property decision.
- [ ] Choose an explicit source licence and contribution policy.
- [ ] Review the complete Git and Actions history for credentials, consumer
  data, private infrastructure details and non-redistributable material.
- [ ] Add complete third-party attributions and verify redistribution rights
  for every bundled dataset and asset.
- [ ] Make the Windows distribution licence-compliant: include the Python
  licence stack, Qt/PySide LGPL notices, corresponding-source or written-offer
  instructions, relinking information, and all other required notices—or use
  appropriately licensed commercial Qt packages.
- [ ] Bind impact records to server-issued calculation evidence so arbitrary
  public clients cannot submit invented aggregate values.
- [x] Disable the public OpenAPI schema in public mode.
- [ ] Add a tested Content Security Policy for the hosted interface.
- [ ] Enable dependency alerts, secret scanning, push protection, code
  scanning, private vulnerability reporting, and branch protection after the
  repository becomes eligible.

## Required before launch

- [ ] Confirm repository owner, support channel, and vulnerability-reporting contact.
- [ ] Verify the official tariff notification, effective date, consumer category, and utility applicability.
- [ ] Review bundled pricing records and source dates.
- [ ] Replace static publication badges with repository-specific CI/release badges.
- [ ] Add the production URL to the README.
- [ ] Enable branch protection and require CI on `main`.
- [ ] Enable private vulnerability reporting and dependency alerts on GitHub.
- [ ] Set `GREENINVEST_PUBLIC_MODE=1` in production.
- [ ] Confirm calculation-worker, queue, cache-size, and TTL limits for the production host.

## Quality gate

- [ ] Python compilation passes.
- [ ] Ruff lint and format checks pass.
- [ ] Mypy passes.
- [ ] Full Pytest suite passes.
- [ ] TypeScript checks and the static Next.js production build pass.
- [ ] Playwright public journeys pass in Chromium; additional supported engines are checked when available.
- [ ] The optional Streamlit compatibility suite passes when legacy code or shared model contracts change.
- [ ] Docker image builds and health check passes.
- [ ] Homepage, both calculator journeys, progress state, result tabs, downloads, and mobile navigation are smoke-tested.
- [ ] Roof preference and mandatory-limit behavior is covered when sizing or constraint code changes.
- [ ] No secrets, personal bills, saved plans, caches, or generated outputs are tracked.
- [ ] README links and screenshots render correctly on GitHub.

## Release

1. Update `CHANGELOG.md` and version metadata.
2. Commit the verified release state.
3. Tag the commit, for example `v4.2.2`.
4. Push the tag; the release workflow creates the Windows desktop ZIP, source
   archive, and one checksum manifest covering both downloads.
5. Deploy the exact tagged source.
6. Record the live URL, commit SHA, model version, tariff version, and dataset hashes.
7. Run a production smoke test and confirm API documentation and shared catalogue editing are disabled.

## After launch

- [ ] Monitor startup failures, calculation errors, and dependency alerts.
- [ ] Recheck tariff and pricing evidence on a documented schedule.
- [ ] Keep personal data out of issue reports and logs.
- [ ] Publish material model/data changes in the changelog.
