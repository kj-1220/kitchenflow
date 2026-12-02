# Current model findings

Admission uses the actual kitchen scheduler for every date. Each proposed basket is forecast alongside accepted commitments; resource-pressure percentages alone no longer pause apps. Provider commands still require independent acknowledgement.

## Paired comparisons

Three identical offered-demand/menu samples per profile, seeds 40–42. Both controllers use the current kitchen and user-specified timing limits. The pressure-only reference compares intake policies; it is not a reconstruction of an earlier app or a policy-fitting exercise.

| Profile | Pressure-only completed tickets | Current completed tickets | Pressure-only online refusals | Current online refusals | Pressure-only unseated guests | Current unseated guests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Indian | 62 | 71 | 16.33 | 7 | 0 | 0.67 |
| American | 348 | 348 | 0 | 0 | 8 | 8 |

Values are averages per service. Indian online acceptance improves but more parties are held before seating; dining-room losses must be considered alongside online completions. American outcomes match between controllers in these samples. Longer ready-time tails can accompany higher throughput.

## Twenty full-service checks

Ten samples per Indian date, seeds 40–49. Counts are totals across ten services.

| Date | Online attempts | Online accepted | Not accepted | Refusal rate | Longest ticket | Cancel / comp needed | Guests left before seating |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-12-07 | 671 | 600 | 71 | 10.6% | 81 min | 0 | 8 |
| 2026-12-14 | 697 | 612 | 85 | 12.2% | 85 min | 0 | 5 |

All accepted production finished in these checks. No tickets took 90 minutes or longer. Kitchens cleared 0–40 minutes after closing; accepted work was not discarded to impose a cosmetic cutoff. Refusals include attempts after intake closed. Full counts, refusal causes, finite-worker/inventory checks and per-run durations are in [automatic_kitchen_validation.json](automatic_kitchen_validation.json).

## Boundaries and verification

The conditional cancel/comp limits remain 45–75 minutes for dine-in and 60–90 for delivery, fixed at acceptance. A breach remains visible after food finishes and is not misrepresented as an issued comp or cancellation. Pickup and unknown service types do not acquire invented cancellation rules. The user’s under-90-minute production requirement also constrains admission.

Forecasts have no future-arrival oracle. They include currently seated parties using planned menu choices, which a real integration would need to estimate until ordering. No conditional cancel/comp breaches occurred in these twenty checks. Forecast error and later demand can still cause breaches in other runs; these samples are not a guarantee. These are modeled outcomes, not measured restaurant performance or mathematical optimality. Staffing, equipment, recipe durations, shared preparation and worker budgets are unchanged.

Tests cover forecast isolation, modeled table departures, protected commitments, packing constraints, applied provider states and playback/experiment parity. Kitchen checks also verify that raw cooking can proceed during a sauce stockout, rice is required before handoff, and combo bread and meat can overlap within worker budgets. [Browser checks](browser_validation.json) cover full services, scheduled cutoff messages, workload history from opening, profile defaults, visible refusal reasons, failed updates and pause/recovery under a controlled packing load.
