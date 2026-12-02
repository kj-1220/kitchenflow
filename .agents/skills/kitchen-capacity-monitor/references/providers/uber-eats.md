# Uber Eats Marketplace

Checked November 15, 2026. Research only; no live calls made.

## Relevant documented endpoints

| Purpose | Method and URL | Scope |
|---|---|---|
| Read restaurant status | `GET https://api.uber.com/v1/eats/store/{store_id}/status` | `eats.store` |
| Set restaurant status | `POST https://api.uber.com/v1/eats/store/{store_id}/status` | `eats.store.status.write` |

The [read-status reference](https://developer.uber.com/docs/eats/references/api/v1/get-eats-stores-storeid-status) exposes status and offline reasons. A provider pause or outside-hours closure is not automatically this integration's state to undo.

The [set-status reference](https://developer.uber.com/docs/eats/references/api/v1/post-eats-stores-storeid-status) accepts `ONLINE` or `PAUSED`, with optional `paused_until` and `reason`. Success is HTTP 204, not the KitchenFlow mock JSON acknowledgement. This endpoint changes order acceptance; it is not a passive overload log.

## Authentication and access

The [authentication guide](https://developer.uber.com/docs/eats/guides/authentication) documents OAuth 2.0 at `https://auth.uber.com/oauth/v2/token`. Regular authorized-store operations use client credentials. Merchant discovery/activation uses a separate authorization-code flow and `eats.pos_provisioning`. Production scopes require approval/whitelisting. Cache tokens and honor their reported expiry instead of minting one for every request. Distinguish token-generation limits from endpoint limits.

## KitchenFlow mapping

A future approved pause adapter could use the write endpoint and read-back verification. The local app already chooses Busy Mode/pause/recovery automatically; a live adapter still needs merchant authorization and provider-specific policy. NORMAL must not automatically reopen an unrelated merchant/provider closure. Do not claim a quoted-time extension, driver-dispatch change, or customer notification from this status endpoint. Those need separate verified capabilities and policy.
