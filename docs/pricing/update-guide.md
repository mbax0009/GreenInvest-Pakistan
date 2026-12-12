# Updating GreenInvest default prices

Routine market-price updates require no Python changes.

## V4 production behavior

The v4 public interface is read-only with respect to bundled market prices.
Visitors cannot alter the process-wide catalogue. Operators update the source
CSV through a reviewed repository change, run the complete validation and test
gate, and deploy an exact verified revision.

The optional legacy development interface retains a local pricing editor for
compatibility, but it is not an administration surface for shared deployments.

## Direct CSV administration

1. Open `data/default_costs.csv` in a UTF-8 capable CSV editor.
2. Edit an existing row or add a row using `schema.md`.
3. Update `effective_date`, `source`, `source_description`, `confidence`,
   `active`, and `editable` as appropriate.
4. Use only documented semicolon-separated `included_components` tokens.
5. Save as UTF-8 CSV with the same filename; do not save as XLSX.
6. Run the pricing, API, and calculation tests.
7. Rebuild and redeploy GreenInvest, then recalculate a synthetic smoke case.

Within one running process, an invalid replacement never partly activates; the
last valid in-memory catalogue remains available when possible. A fresh v4
deployment with no valid catalogue fails calculations clearly instead of
silently using only the apparently valid rows.

The live file has exactly 21 columns. Do not remove, rename, reorder, or add
private columns; atomic validation rejects a different header.
