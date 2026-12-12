# Default costs validation

Validation is atomic and occurs in temporary memory.

The loader checks file readability, UTF-8 CSV parsing, exact columns, duplicate
headers, required fields, unique IDs, enumerations, supported technologies,
units, finite non-negative numbers, exact/range shape, valid dates, positive
sizes, accepted `included_components` tokens, duplicate active exact sizes,
and overlapping active ranges. The authoritative header contains 21 columns.

Activation sequence:

1. read the complete raw file;
2. normalise whitespace and categories;
3. validate every row and cross-row relationship;
4. build immutable records;
5. calculate raw-file and active-record hashes;
6. calculate freshness warnings;
7. activate the complete catalogue.

On failure, the attempted file is not partly applied. The process-local
last-valid catalogue remains active when available. Without any valid
catalogue, energy and backup evidence continue, while unpriced plans are
excluded from financial ranking.

Detailed validation failures are retained for operator diagnostics. Public API
responses and pages use restrained error language and must not expose consumer
inputs, credentials, filesystem paths, or internal tracebacks.
