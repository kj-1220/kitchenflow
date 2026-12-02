# Toast input integration

Researched November 15, 2026. Toast is KitchenFlow's intended POS source. The simulator remains the classroom demonstration source; no live Toast connector or webhook receiver is implemented.

## Intended flow

```text
Toast orders + item preparation updates
  -> authenticated ingestion + deduplicated restaurant order state
  -> recipe, station, equipment and staffing mapping
  -> KitchenFlow capacity evaluation
  -> confirmed overload/recovery event
  -> authorized delivery-platform adapters + verification
```

Read restaurant activity from Toast. Do not create a second ordering system. Where delivery orders already arrive in Toast, count that work once; correlate external IDs before ingesting a second provider feed. Toast access does not confer permission to control DoorDash, Uber Eats, or Grubhub.

## Documented entry points

| Need | Official API / event | Use |
|---|---|---|
| Order changes | [Orders webhook](https://doc.toasttab.com/doc/devguide/devOrdersWebhookRef.html), `order_updated` | Complete order payload, event GUID, timestamp and restaurant context; new orders also arrive as updates |
| Reconcile a known order | `GET /orders/v2/orders/{orderGuid}` | Fetch authoritative current order after uncertain or conflicting updates |
| Initial load / missed updates / history | [Get multiple orders](https://doc.toasttab.com/openapi/orders/operation/ordersBulkGet/), `GET /orders/v2/ordersBulk` | Paginated retrieval by modification window or business date; do not assume a complete history from one page |
| Menu and dining-room context | [Reservation integration checklist](https://doc.toasttab.com/doc/cookbook/apiIntegrationChecklistReservation.html) | Menus and configuration references, including tables, dining options and service areas |
| Actual staff attendance | [Labor time entries](https://doc.toasttab.com/openapi/labor/operation/timeEntriesGet/) | Optional permitted source for clock-in/out data; job/station allocation still needs mapping |

The orders bulk API requires the restaurant identifier in `Toast-Restaurant-External-ID`. Modification windows are inclusive at the start and exclusive at the end. Use stored watermarks with overlap/deduplication; respect pagination, local business-day cutoffs and Chicago daylight saving time. Follow [Toast rate limits](https://doc.toasttab.com/doc/devguide/apiRateLimiting.html); use webhooks for routine changes and bounded reconciliation for gaps.

## Operational mapping

[Toast's order object summary](https://doc.toasttab.com/doc/devguide/apiOrdersOrderObjectSummary.html) distinguishes payment from preparation. Selection `NEW` and `HOLD` are not fired work; `SENT` is fired; `READY` is completed preparation and depends on Toast KDS. Payment completion does not establish cooking completion. Future orders are scheduled demand until appropriately released. Remove voided/deleted work and reconcile edits at selection level.

Maintain restaurant/order/check/selection IDs and source modification time. Update existing work instead of appending another ticket on every webhook. Maintain separate waiting, fired and fulfilled quantities. Validate actual field behavior with the restaurant's configured devices and ordering integrations before using it to release workload.

Toast table references and recorded guest counts can support service context when populated. They do not establish that every physically seated guest has an open check, or that a closed check means a table is empty. A host/seating source may still be necessary for accurate occupancy. Likewise, do not infer which delivery provider originated an order solely from a generic delivery dining option; validate channel/external-ID mapping at the merchant.

Toast item identities are inputs to a restaurant-maintained recipe/resource map, not automatic measurements of cook minutes, shared prepared components, equipment contention or station staffing. Keep those assumptions explicit. Missing completion events, unknown item mappings or a stale feed produce an uncertain observation, not an automatic recovery signal. Feed-health and operational status must remain separate.

## Access and implementation boundary

[Integration types](https://doc.toasttab.com/doc/devguide/apiIntegrationTypes.html) distinguish standard, custom and partner access. [Standard access](https://doc.toasttab.com/doc/devguide/devApiAccessUserGuide.html) is read-only and excludes sandbox access. Its [webhook subscriptions](https://doc.toasttab.com/doc/devguide/devApiAccessWebhookSubscriptions.html) include orders, subject to restaurant access and permissions. A distributed product may need the partner route; confirm access before selecting a deployment path.

Use [Toast authentication](https://doc.toasttab.com/doc/devguide/authentication.html) with server-side credentials and least-privilege scopes such as `orders:read`. Validate [webhook signatures](https://doc.toasttab.com/doc/devguide/apiMessageSigning.html) over the original body and timestamp, check freshness, and persist/deduplicate event GUIDs. Acknowledge after durable acceptance; process asynchronously. Do not send customer contact, payment or delivery-address data to the reasoning model for capacity calculation.

Before claiming a working connector, demonstrate authorized restaurant access, signed event ingestion, restart persistence, duplicate/out-of-order handling, reconciliation, mapped item lifecycle, stale-feed behavior and read-only POS operation. Current test fixtures validate the local workflow, not a Toast connection. Delivery intervention and live adapters remain separate unresolved work.
