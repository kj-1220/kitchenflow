# Grubhub Marketplace

Checked November 15, 2026 using the rendered official developer portal. Text-only retrieval showed a loading screen; public documentation was read in a browser. No login or live API call was made.

## Current busy-interval capability

The [Busy Mode Intervals guide](https://developer.grubhub.com/docs/7tziHSmyEsGZuUXGGr36mT/busy-mode-intervals) describes time-bounded busy status and additional delivery ETA. It affects Grubhub-managed delivery ETAs, not pickup or self-delivery ETAs. Intervals expire and can be queried, updated, or cleared. This is relevant to the team's problem but changes customer expectations; it is not the same as an internal notification.

The [current API reference](https://developer.grubhub.com/api/busy-intervals) documents these relative paths:

| Purpose | Method and path |
|---|---|
| Inspect active interval | `GET /pos/v1/merchant/{merchant_id}/busy` |
| Create busy interval | `POST /pos/v1/merchant/{merchant_id}/busy` |
| Update interval | `PUT /pos/v1/merchant/{merchant_id}/busy/{busy_interval_id}` |
| Clear active interval | `DELETE /pos/v1/merchant/{merchant_id}/busy` |

Fields include nonnegative `eta_increase_seconds` and UTC `start_time` / `end_time`, with end after start. Creation/update returns interval data with HTTP 200; clearing returns 204. Do not infer retry/idempotency behavior from those codes alone. Use the approved environment's base URL rather than guessing one from examples.

## Authentication and availability

The [authentication guide](https://developer.grubhub.com/docs/6jV3D6ozbHGczQiB3nRT3v/authentication) specifies a partner key plus MAC/HMAC authorization using provisioned client credentials. Signing includes the actual serialized body, method, URI, host/port, and nonce. Treat public sample code as illustrative; implement and test current byte encoding and signing rather than copying older Python examples. No signing keys are bundled here.

[Merchant availability/status](https://developer.grubhub.com/docs/2Tob0DK73t4CHJO80evsHB/managing-merchant-availability-and-status) documents separate intraday open/close and longer-term status controls. These are not interchangeable with busy intervals.

The older [Grubhub Developers Zendesk portal](https://grubhub-developers.zendesk.com/hc/en-us) explicitly marks its docs deprecated. Use current `developer.grubhub.com` contracts.

## KitchenFlow mapping

Busy intervals are the closest reviewed provider feature to the original timing-coordination problem. The local app selects timing buffers and recovery automatically. A live adapter still needs an authorized-store policy for the ETA increment, interval length and reversal behavior. A zero default ETA increment in the schema is not permission to choose a zero-increment policy. The skill keeps local notifications separate from this future adapter.
