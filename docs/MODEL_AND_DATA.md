# KitchenFlow guide

Both restaurants stop seating 30 minutes before closing and stop accepting new orders 15 minutes before closing. Indian: seating ends 8:30 PM, orders end 8:45 PM, closing 9 PM. American: seating ends 9:30 PM, orders end 9:45 PM, closing 10 PM. Accepted work continues until finished. Guest arrivals and new online offers end at their respective cutoffs. The American Traffic forecast counts only arrivals before those cutoffs.

## Start a service

KitchenFlow helps explain one operational decision: when shared kitchen workload warrants changing online intake, and when it is safe to reopen. The Indian profile is the primary case, using real restaurant constraints and historical Toast demand with documented production estimates. American is an optional what-if case for online-heavy demand; its fixed kitchen configuration and demand are estimates, with refused demand and timing misses retained in the results.

In **Monitor**, select a restaurant, date and time range, then press **Start Service**. Service starts without running calibration. Every date uses schedule-based admission. Each incoming basket is checked against accepted kitchen commitments and the user-specified limits. Saved comparisons provide evidence without changing this behavior.

| Range | Hours shown |
| --- | --- |
| All Day | Opening to closing |
| Afternoon | 2–5 PM; pauses at 5 PM |
| Dinner | 5 PM to closing |

Choose a profile on your first visit. The browser remembers the profile, date, time range and traffic scenario. Changing profiles starts with Dinner for Indian or All Day for American. Earlier kitchen work carries into a later start, and the workload chart shows the history from opening. Accepted orders finish after closing. After Afternoon pauses, **Play** continues into dinner.

**Start Service** draws fresh arrivals and dishes on every new run, including after a page reload. **Replay** preserves the selected run’s random input.

Playback runs at the Fast pace. **Pause** holds the displayed service time. **Return to Settings** ends the current run and opens setup with the selected options. **Replay** restarts the same service, paused. After completion, **Return to Run Menu** opens setup and **Replay Service** restarts the completed run paused. Visiting Menu, Kitchen or Traffic pauses playback and preserves the run in the tab.

## Understand the monitor

The Monitor tracks the work entering the kitchen, the food still being prepared, and the cooks and equipment available to finish it. The agent uses that information to adjust online ordering as the kitchen gets busy and recovers.

Every five minutes, it checks which station or staff role is limiting production and whether unfinished work is building up. It also estimates completion times using the dishes ordered, their preparation steps, and the work already in progress.

| App state | What the agent does |
| --- | --- |
| Accepting Orders | Keeps ordering open while the kitchen can take more work. |
| Busy Mode | Keeps ordering open and requests extra preparation or delivery-estimate time because the kitchen is overloaded. |
| Paused | Temporarily stops new orders from that app when the schedule checks find no room for more work within the time limits. |
| Closed | Ends new ordering at the scheduled intake cutoff. |

The agent turns on **Busy Mode** after two consecutive checks show more incoming or unfinished work than the available cooks or equipment can handle in a 15-minute period. It removes the extra time after two checks show that the work fits within capacity and the backlog has stopped growing.

**Pausing is a separate decision.** The agent tests small orders across the menu to see whether any can finish on time without making accepted orders late. If it pauses ordering, it checks again every five minutes and requests reopening as soon as a checked menu order can fit. Ordering may reopen in Busy Mode while the kitchen continues catching up. Accepted orders keep cooking throughout.

Every incoming order is checked individually, including in Busy Mode. A large order may be refused while smaller orders can still be accepted. The preparation and waiting-time limits are explained under **Understand kitchen timing** below.

### Read the screen

- **Kitchen Status** shows what is slowing production and whether the backlog is growing.
- **Delivery-app cards** show each app’s confirmed state. A pending update has not taken effect; the card changes only when that app acknowledges it.
- **Orders** shows accepted kitchen work. **Activity** shows the agent’s decisions and app updates.
- **Results** shows completed orders, waiting times, refused orders and tickets flagged as needing a cancel/comp decision. The flag does not cancel the order or issue a comp.

## Understand kitchen timing

Cooks share finite hands-on time. Indian pan work shares chef attention throughout the cooking step, so several pans can progress together. The technical reference gives the attention estimate. Equipment stays occupied while food cooks or waits for required attention. Prepared ingredients come from finite batches. Replenishment also takes staff and equipment. Chicken Tikka Masala, Butter Chicken and Chicken Makhani draw from one cooked tikka stock and finish to order in their own sauces. Batches use the same tandoor and chef as other orders. Plating takes 36 seconds per dish that needs it and can start while naan cooks. Indian pickup and delivery packing takes 20 seconds per ticket once the food and sides are ready. Included rice is charged once at handoff. Tickets finish after every dish and all handoff work. Displayed completion estimates include accepted tickets and seated parties still ordering, using the same production forecast as admission.

Combo curry and bread have separate preparation paths. Assorted tandoor platter portions can occupy separate skewer positions concurrently. They still compete for the same chef and finite equipment, and packing waits for all components. Menu times follow the longest dependent cooking path; queueing, shared-worker contention and handoff add time to actual tickets.

Indian bread and meat use separate wall and skewer space in one tandoor and share one chef. Waiting naan can share handling and bake together, up to 12 in the oven. The time charged per load is a model estimate. Opening bulk preparation uses the same pots, tandoor and cooks before service. Active cooking gets attention first. Waiting work accounts for recipe duration and arrival time so long raw cooking can begin before quick sides. The scheduled helper handles preparation when available so it does not unnecessarily occupy a station chef.

American wings of the same kind can share a basket before cooking starts, within its finite load limit. They keep separate finishing and handoff tasks. Burgers and both fries dishes draw from short-held shared batches near handoff. Fries use the same fryer capacity as wings and other fried food. The afternoon prep shift rebuilds shared vegetable and sauce stock. Dedicated finishing and packing coverage is scheduled in advance. Pickup and delivery use a 20-second final bag and check after assembly.

Both profiles use the user-specified conditional cancel/comp limits: **45–75 minutes for dine-in and 60–90 minutes for delivery**. Pickup has no separate service target or cancel/comp threshold. Every proposed ticket must also be forecast to finish in under 90 minutes, including cooking and handoff. Admission protects accepted commitments; active cooking continues. These are forecast checks, not a guarantee that actual completion will remain within the limits.

The seating queue retains its existing 30-minute assumption. After ordering, dine-in and delivery tickets are checked against their individual cancel/comp limits. Accepted kitchen work is retained; crossing a limit does not automatically remove a guest or cancel an order.

## Check the restaurant inputs

**Menu** lists recipe stages and timing assumptions. **Kitchen** lists staffing, equipment and preparation. **Traffic** shows demand for the selected date and channel.

| Profile | Kitchen | Demand |
| --- | --- | --- |
| Indian | 50 seats; 10 AM–9 PM; closed Tuesdays | Anonymous Toast records |
| American | 180 seats; 11 AM–10 PM daily | Estimated weekly scenario |

The default Indian date, December 7, 2026, uses December 1, 2025 as its Toast baseline—the corresponding first Monday. December 8 is comparison-only. Missing-date fallbacks are labeled; no growth is added. Order origin remains separate from pickup, delivery or dine-in classification.

American Mondays and Thursdays emphasize online orders; weekends emphasize dining. Each weekday and channel has its own arrival curve. These volumes and patterns are assumptions, not recorded restaurant demand.

The optional **dinner stress test** doubles party arrivals and triples online arrivals from 6–6:30 PM.

## Toast data tables

These are imported historical Toast figures, not generated service results. Source period: September 1–December 9, 2025. Order Details supplies orders and recorded guests; Product Mix supplies sold-item quantities.

### Report coverage

| Measure | Recorded value |
| --- | --- |
| Order Details orders | 7,356 |
| Voided orders, excluded from demand | 119 |
| Non-voided orders used for demand | 7,237 |
| Observed dates | 89 |
| Product Mix sold units | 33,215 |
| Orders outside the modeled service hours | 69 |

### Orders by service and origin

| Service | Recorded origin | Classification | Orders |
| --- | --- | --- | --- |
| Delivery | DoorDash | explicit | 1,869 |
| Delivery | In-store | explicit | 53 |
| Delivery | Toast online | explicit | 278 |
| Delivery | Uber Eats | explicit | 2,797 |
| Delivery | Unspecified | explicit | 2 |
| Dine-in | In-store | explicit | 2 |
| Dine-in | In-store | inferred from table | 1,282 |
| Pickup | DoorDash | explicit | 67 |
| Pickup | In-store | explicit | 386 |
| Pickup | Toast online | explicit | 364 |
| Pickup | Uber Eats | explicit | 111 |
| Unknown | In-store | unresolved | 26 |

The rows total 7,237 orders. Dine-in includes 2 explicitly labeled orders and 1,282 inferred from a populated table; 26 orders have unresolved service type. Origin and service type are separate: a DoorDash pickup remains pickup. These records do not identify a historical Grubhub share.

### December Monday records

| Recorded date | Use | Total orders | Dine-in orders | Recorded dine-in guests | Pickup orders | Delivery orders | Unresolved orders |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2025-12-01 | Baseline for December 7, 2026 | 83 | 11 | 28 | 13 | 59 | 0 |
| 2025-12-08 | Comparison only | 82 | 11 | 19 | 10 | 60 | 1 |

December 1 is the first Monday of December 2025 and is the sole historical baseline for December 7, 2026. December 8 is a comparison, not an additional forecast input. September Mondays are not pooled into this forecast, and no growth is added. Recorded guests are not interchangeable with order counts.

### Baseline orders by recorded hour

| Recorded hour | Dine-in orders | Pickup | Delivery | Unresolved | Total |
| --- | --- | --- | --- | --- | --- |
| 10–11 AM | 0 | 1 | 1 | 0 | 2 |
| 11 AM–12 PM | 0 | 0 | 2 | 0 | 2 |
| 12–1 PM | 2 | 0 | 4 | 0 | 6 |
| 1–2 PM | 0 | 0 | 1 | 0 | 1 |
| 2–3 PM | 0 | 0 | 5 | 0 | 5 |
| 3–4 PM | 1 | 0 | 5 | 0 | 6 |
| 4–5 PM | 2 | 1 | 5 | 0 | 8 |
| 5–6 PM | 0 | 2 | 10 | 0 | 12 |
| 6–7 PM | 3 | 4 | 17 | 0 | 24 |
| 7–8 PM | 3 | 2 | 5 | 0 | 10 |
| 8–9 PM | 0 | 3 | 3 | 0 | 6 |
| 9–10 PM | 0 | 0 | 1 | 0 | 1 |

These are original order-opening hour buckets. The one 9–10 PM order is retained here; the service model folds out-of-hours records into the nearest service hour. Opening time is an arrival proxy, not a measured kitchen firing or completion time.

### Recorded party sizes

| Guests recorded on an order | December 1 orders | December 8 orders |
| --- | --- | --- |
| 1 | 0 | 4 |
| 2 | 7 | 6 |
| 3 | 2 | 1 |
| 4 | 2 | 0 |

### Most frequently sold menu items

| Item | Product Mix sold units |
| --- | --- |
| Garlic Naan | 4,723 |
| Butter Chicken | 2,959 |
| Chicken Makhani | 2,090 |
| Tandoori Naan | 1,715 |
| Lassi | 1,523 |
| Vegetable Samosa | 1,399 |
| Chicken Tikka Masala | 1,337 |
| Palak Paneer | 1,150 |
| Steamed Basmati Rice | 1,060 |
| Chicken Vindaloo | 805 |
| Chicken Steamed Mo:Mo | 696 |
| Chicken Biryani | 538 |
| Mango Lassi | 536 |
| Lamb Samosa | 469 |
| Paneer Tikka Masala | 356 |

This table shows the 15 largest quantity rows across the whole report period. The Menu page lists named items. The model accounts for sales entered outside the named menu using an anonymous workload estimate. Product Mix provides item quantities. Basket sizes and channel-specific item mixes remain modeling assumptions.

Historical accepted orders do not measure refused or abandoned demand. Payment records do not establish cooking completion. Missing dates are not zero-demand observations.

## Interpret the results

The controller checks each order against the production schedule and accepted work. If the current task order cannot fit a proposed Indian order, the controller tests two other ways to prioritize kitchen tasks. It applies the first one that fits the new order and protects accepted commitments. At intake cutoff it checks for a task order that clears the remaining tickets sooner. A rejected basket does not automatically pause delivery apps. The controller probes menu routes for remaining capacity, then checks each actual order. Service Complete shows accepted and refused orders alongside dine-in guest outcomes.

Busy Mode still responds to sustained resource pressure. Paused now means no tested menu route fits the current schedule; reopening is requested when a route fits again. Each actual basket is still checked, and each app must acknowledge its status update.

Kitchen scheduling assigns accepted work to finite staff and equipment. The monitoring agent uses explicit capacity and persistence rules to control intake; it does not search for a mathematically optimal operating plan.

Read completion times together with refused orders, guest departures and unfinished work. Shorter waits can result from accepting fewer orders.

Toast supplies historical demand and menu evidence, not measured cooking productivity. Missing labor intervals, batch yields and equipment footprints are estimates. The American profile is a constructed scenario. Results describe behavior under those inputs, not verified restaurant performance.

Toast and delivery-app accounts are not connected live.

The restaurant source PDF preserves the supplied operating constraints. Its “App uses now” comparison columns describe an earlier app and are not current settings.

## Delivery-app Busy Mode sources

Busy Mode and pausing are separate provider capabilities. The sources below describe the real products; KitchenFlow exercises local status receivers and does not connect to merchant accounts.

| Provider | Busy Mode capability | Stopping new orders | Official evidence |
| --- | --- | --- | --- |
| DoorDash | Adds preparation time; its merchant guide also describes order pacing. KitchenFlow does not invent a numerical reduction in arrivals. | Separate pause control | [Busy Mode and pacing](https://merchants.doordash.com/en-us/learning-center/restaurant-staffing-shortages), [store status](https://help.doordash.com/en-us/merchants/article/what-is-my-store-status) |
| Uber Eats | Merchant chooses additional fulfillment time and how long Busy Mode lasts. Individual-order delays are a separate control. | Pause new orders, then resume | [Merchant guide: Busy Mode, delays and pause/resume](https://merchants.ubereats.com/us/en/academy/storefront/) |
| Grubhub | A timed ETA increase for Grubhub-managed deliveries; excludes pickup and self-delivery. Intervals can expire or be cleared. | Separate merchant availability control | [Busy Mode intervals](https://developer.grubhub.com/docs/7tziHSmyEsGZuUXGGr36mT/busy-mode-intervals), [API fields and operations](https://developer.grubhub.com/api/busy-intervals), [start/stop orders](https://get.grubhub.com/help-center/start-stop-grubhub-orders/) |

KitchenFlow's timing extension is its modeled clearance estimate rounded up to five minutes, with a minimum of five. That formula is an implementation assumption, not a provider requirement or a fixed dish-time target. Recovery clears the extension; otherwise its interval ends at service closing. Provider-specific live access, authorization and supported operations would need an approved integration. A merchant tablet feature is not proof of a publicly available API for that feature.

Yes, the agent can still pause all three delivery apps if no tested menu route fits the kitchen's remaining schedule. Each app must acknowledge its own pause. Accepted food keeps cooking, direct ordering is evaluated separately, and a feasible route triggers reopening at the next check.
