# Verify and report

Read receiver state after delivery. Success requires the notification ID to appear in that provider's receipt ledger; a sent request or model assertion is insufficient.

Distinguish:

- `observed`: read-only inspection; no delivery attempt.
- `complete`: all pending committed notifications reconciled with receiver IDs.
- `partial`: at least one provider remains unresolved; include the specific failure category.
- `invalid` / `error`: malformed data, inaccessible session, or transport/contract failure prevented a trustworthy result.

The runner emits structured JSON with a trace ID and stage records. Use it to report observed state, simulated time, bottleneck, notification attempts, receipts, and unresolved providers. Keep a brief operational explanation; do not expose internal chain-of-thought or copy customer data.

If retries are exhausted, stop and report the pending work. A later bounded invocation can safely retry using the same event IDs. Never switch to a real vendor endpoint as a fallback.
