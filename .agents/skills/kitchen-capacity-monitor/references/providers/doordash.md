# DoorDash Marketplace

Checked November 15, 2026. Research only; no live calls made.

## Documented endpoints

| Purpose | Method and URL |
|---|---|
| Read store | `GET https://openapi.doordash.com/marketplace/api/v1/stores/{location_id}/store_details` |
| Activate/deactivate store | `PUT https://openapi.doordash.com/marketplace/api/v1/stores/{location_id}/status` |

The [Marketplace reference](https://developer.doordash.com/en-US/api/marketplace/) supplies the full endpoint and models. Its order-confirmation model also has `prep_time`; that is an order-specific readiness field, not a generic overload event.

The [store-status guide](https://developer.doordash.com/en-US/docs/marketplace/how_to/store_and_item_status/) describes `is_active`, deactivation `reason`, `notes`, and optional end time. Reactivation uses `is_active: true`. Choose either the documented end-time mechanism or duration mechanism, not both. The guide warns that omitting an end date can cause a two-week deactivation. Reactivation errors such as account/menu issues require correction, not repeated retries. Parameter naming differs between guide (`merchant_supplied_id`) and reference (`location_id`); confirm the authorized integration's mapping.

## Authentication and access

The [Marketplace JWT guide](https://developer.doordash.com/en-US/docs/marketplace/how_to/JWTs/) documents a Bearer JWT, `auth-version: v2`, and provider User-Agent. Credentials include developer ID, key ID, and signing secret. The JWT uses HS256; do not reproduce the prose typo in the guide that says HS265. Legacy `pointofsale.doordash.com` integration authentication is different.

[Marketplace access is limited](https://developer.doordash.com/en-US/docs/marketplace/overview/getting_started/requesting_access/); application and approval are distinct from having an account. Drive courier-delivery APIs are a different product and do not establish Marketplace store-control permission.

## KitchenFlow mapping

Reading store state could support reconciliation. Changing `is_active` stops/resumes new ordering and requires a separately authorized live-adapter policy. The normal local app already selects Busy Mode/pause/recovery automatically. Do not convert KitchenFlow NORMAL into unconditional activation, or use store-disconnect/offboarding to represent temporary overload. No tested passive-notification adapter is established here.
