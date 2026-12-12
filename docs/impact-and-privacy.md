# Anonymous impact measurement and feedback

GreenInvest queues a deliberately small impact event after every completed calculation, independently of whether the person answers the optional feedback survey. When the central project store cannot be reached, the web or desktop interface keeps the minimal event on that device and retries it after the connection returns. Server-side hashes and a unique analysis token make delivery idempotent, so a retry does not create a second analysis record. Feedback remains optional and is stored only after the person gives explicit permission for anonymous project evaluation.

## What is measured

A completed-analysis event contains:

- a random analysis token, stored only as a salted hash;
- a random browser-session token, stored only as a salted hash;
- selected city and a broad residential, commercial/institutional, or custom segment;
- recommendation or installer-quote journey;
- INSTALL, CONDITIONAL, or DO NOT INSTALL verdict group;
- selected solar capacity, battery capacity, and screening system value; and
- counts of generated solar sizes, generated battery sizes, and fully evaluated configurations.

These fields support the dashboard's cities, quotation share, customer-segment share, evaluated capacities, approximate PKR value, recommendation outcomes and selected-system composition. Public composition values are presented as percentages; the small completed-analysis total is not displayed publicly. The private owner view retains operational totals.

## Optional feedback

The result asks:

1. Was this recommendation useful? -- Yes / Partly / No
2. Are you currently considering solar? -- Yes / Exploring / No
3. Did GreenInvest help you understand your options? -- Yes / Partly / No
4. Will you obtain or install a different system because of this analysis? -- Yes / Maybe / No
5. Optional comments
6. Permission to use the anonymous response for project evaluation

GreenInvest does not ask for a name or contact details. The comment field tells people not to include names, addresses, account numbers, or other identifying details.

## What is not stored

The impact tables do not store names, email addresses, IP addresses, user agents, account numbers, raw electricity bills, monthly consumption, budgets, roof details, appliance inventories, or downloaded plans. The public API returns aggregate counts only; it never returns individual records or comments. A protected owner-only endpoint can return consenting responses and optional comments after server-side token verification.

City is retained because geographic representation is a stated evaluation measure. Operators evaluating very small or sensitive samples should publish broader regional groups instead.

## Evidence threshold and wording

GreenInvest does not display a formal understanding claim until at least 10 consenting feedback responses exist by default. The threshold can be increased with `GREENINVEST_IMPACT_MINIMUM_FEEDBACK_SAMPLE`. A displayed statement describes the relevant response group, for example:

> 84% of consenting respondents reported that GreenInvest improved their understanding of solar options.

Dashboard aggregates are recomputed from durable server records and duplicate delivery retries are ignored. Public bars show shares within their named recorded group, while feedback bars show Yes, Partly/Exploring/Maybe and No shares among optional survey responses. Session hashes are not identity records. Completed assessments, feedback, installations, and realised savings remain separate evidence categories; GreenInvest does not silently relabel one as another.

The public wording therefore presents these figures as verified **project records of completed assessments**. It does not claim that an assessment proves a purchase, installation, realised saving, or causal outcome without separate follow-up evidence.

## Storage and deployment

- Hosted stateless deployments use the private central impact tables when `GREENINVEST_IMPACT_SUPABASE_URL` and `GREENINVEST_IMPACT_SUPABASE_SECRET_KEY` are configured.
- The central tables enable row-level security, grant no browser role table access, and expose only service-role functions. The secret key is sent only by the Python service and must never appear in frontend code.
- Windows and ordinary local runs default to `%LOCALAPPDATA%/GreenInvest/impact-v1.sqlite3`.
- Official Windows releases v4.2.1 and newer forward the minimal anonymous event and consenting feedback while online to the GreenInvest central service. Operator-built editions can override or disable the receiver with `GREENINVEST_IMPACT_RECEIVER_URL`.
- A long-running shared deployment without central storage can set `GREENINVEST_IMPACT_DB_PATH` to a SQLite file on a durable, backed-up volume.
- Stateless functions set `GREENINVEST_SERVERLESS=1`; file-backed collection is disabled there rather than presenting temporary files as durable data.
- Set `GREENINVEST_IMPACT_COLLECTION=0` to disable collection everywhere.
- Set a deployment-specific secret `GREENINVEST_IMPACT_HASH_SALT` before collecting a shared pilot.
- Set `GREENINVEST_IMPACT_OWNER_TOKEN` to a long random secret before using the private owner dashboard at `/owner/impact/`.

There is no analytics SDK, tracking pixel, third-party cookie, or browser profiling. The central adapter uses the standard-library HTTPS client, and local storage uses Python SQLite. Operators remain responsible for consent wording, retention, access, deletion, backup, and applicable privacy law in their deployment.

## How the owner receives feedback

1. Every completed calculation queues a small anonymous analysis event without waiting for survey feedback.
2. A person may answer the optional survey and explicitly permit anonymous evaluation.
3. The GreenInvest API stores the event in the central private database. The interface confirms owner receipt only after that write succeeds.
4. The owner opens `/owner/impact/`, enters the private token for the current session, and views totals or downloads a CSV.

The token is kept in page memory only. It is not stored in local storage, cookies, or the address. Locking or refreshing the page removes it. CSV cells beginning with spreadsheet formula characters are escaped before export.

If the device is offline, a pending calculation event is retried when connectivity returns. Optional feedback is confirmed only after it reaches the owner; a failed feedback submission remains visibly unsent rather than being counted as centrally received.

## Public recommendation chart

The hosted project starts its public recommendation percentages at the UTC
timestamp in `GREENINVEST_PUBLIC_VERDICTS_SINCE` in `vercel.json`. The denominator
is all analyses recorded from that instant, including the boundary. Before the
first new outcome the chart displays a waiting message. The cutoff has no
effect on other project totals, charts, owner records, or saved reports.
Self-hosted deployments without a cutoff use their whole history. The central
adapter caches the pre-cutoff counts per worker. Restart workers if deleting
or correcting historical records.
