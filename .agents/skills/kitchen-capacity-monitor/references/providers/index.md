# Delivery-provider API research

Verified November 15, 2026 against official provider documentation. Read only the relevant provider file when designing an adapter.

| Provider | Documented relevant capability | Detail |
|---|---|---|
| DoorDash | Marketplace store availability and order-preparation fields; partner access required | [doordash.md](doordash.md) |
| Uber Eats | Restaurant online/paused status; scoped OAuth and approval | [uber-eats.md](uber-eats.md) |
| Grubhub | Busy intervals with ETA increases, plus availability operations; partner credentials | [grubhub.md](grubhub.md) |

The existing KitchenFlow notification JSON is an internal contract. The reviewed APIs do not establish a shared passive capacity-notification operation across all providers. Documented pause/ETA operations are interventions; this research does not authorize choosing one.

## Before implementing a live adapter

Establish the merchant's approved integration, environment, location ID, credentials/scopes, and selected intervention. Define its duration, bounds, reversal conditions, and handling of already-accepted orders. Read back provider state before and after a mutation. Restore only a state owned by this integration; do not override a merchant closure or a provider safety/account pause.

Use exact current provider schemas, modern tested signing libraries, server-side secret storage, explicit timeouts and bounded retries. Verify idempotency semantics separately for each API; local mock IDs are not evidence of vendor idempotency. Test in the provider-approved environment. Recheck docs before live work.

Live adapters are not implemented in this skill; the executable runner rejects external origins. Access approval, merchant authority, and the intervention decision are outstanding requirements, not tasks to guess or simulate as completed.
