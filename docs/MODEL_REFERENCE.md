# KitchenFlow technical model reference

Both restaurants stop seating 30 minutes before closing and stop accepting new orders 15 minutes before closing. Indian: seating ends 8:30 PM, orders end 8:45 PM, closing 9 PM. American: seating ends 9:30 PM, orders end 9:45 PM, closing 10 PM. Accepted work continues until finished; later attempted orders are counted as not accepted.
Schedule changes invalidate cached comparison reports. Every automatic run uses schedule-based admission, including dates without a saved report; historical comparison metrics do not validate a changed schedule.


Current numerical assumptions, data mappings and scheduler details for maintainers. The reader-facing guide is `docs/MODEL_AND_DATA.md`. This reference is not rendered into the app guide.

## Which source controls which input

| Source | Controls |
| --- | --- |
| Original six-page restaurant PDF | Reported seats, service hours, equipment, staffing and kitchen practices. Timings, capacity and demand estimates require interpretation. |
| Toast Order Details | Accepted-order volume, weekday and hourly patterns, order origin and service classification, recorded guest counts, order amounts |
| Toast Product Mix | Item identities, aggregate quantities and relative sampling weights |
| Published recipes | Missing preparation methods and timing context |
| Explicit estimates | Missing labor, equipment footprints, baskets, batch yields and less-documented recipes |

The restaurant document specifies raw starts for tandoor items and appetizers. It asks whether tikka used in sauced chicken curries cooks to order. The approved prototype scenario keeps raw starts for standalone tandoor dishes and appetizers, and cooks the tikka for three sauced curries in shared batches. Its stirring requirement is represented by recurring attention, following the project clarification that chefs tend multiple dishes. Chef effort and elapsed equipment occupancy are accounted for separately.

## Owners’ worksheet audit and proposed kitchen workflow

The worksheet combines restaurant descriptions, guesses, open questions and an older app configuration. The page review below separates those inputs. The proposed workflow describes how to represent the kitchen. The following sections document what the current app actually runs. [Owners’ worksheet](../app/static/restaurant-assumptions.pdf)

| Page | What the worksheet supports | How to model the work |
| --- | --- | --- |
| 1. Restaurant and demand | 50 seats, 10 AM–9 PM service and Tuesday closure are reported operating details. The sales split, daily ticket totals, busy periods and party mix are approximate. The worksheet reports closing time. The established intake cutoff is a separate operating decision. | Use the requested matching-day Toast snapshot for volumes, channel mix, party sizes and hourly shape. For Indian, use the settled 8:45 PM intake cutoff and 9 PM closing time. The older app column describes that app’s settings. |
| 2. Demand estimates and recipes | The weekend counts of 21 parties and 29 pickups are derived from sales, check sizes and an assumed order count. The approximately 90-minute visit includes eating, packing leftovers and payment. The recipe table distinguishes equipment occupancy from hands-on labor and leaves most labor cells blank. The 20–30 minutes describes cooking raw tikka. Whether the chicken used in the sauces is cooked ahead remains an open question. | Use Toast counts in place of the sales-derived counts. Keep table occupancy and order placement separate from cook time. Represent raw tandoor work as a timed load with separate loading, tending and unloading. For the three approved sauced curries, schedule that work in finite batches before the portion is needed. |
| 3. Menu, sides and handoff | The dish shortlist comes from public listings. One entrée and one naan per dine-in guest is a stated simplification. Rice is included with curry. A standard curry’s 5–8 minutes describes the to-order finish. Extra-step curries are listed at about 15 minutes in total. The five-minute dine-in handoff includes waiting on naan. The 2–5 minute packing estimate covers the complete packing step. | Use Toast to weight the full menu and treat the dine-in portion rule as an estimate. Start bread and curry on parallel routes when resources allow. Reserve prepared rice once, add actual plating and packing labor once, and let readiness depend on the last required component. Keep the extra-step curry range as a separate route. |
| 4. Oven, burners and stock pots | One tandoor and up to 12 naan are reported. Four burners are assigned to curry. Borrowing the appetizer burner depends on its availability. The page identifies dedicated and unusable burners and gives two stock-pot positions without a complete physical map. | Treat wall space, skewer space and oven access as claims on the same oven. Run shared versus separate stock-pot burner scenarios until the physical assignment is clear. Keep fired food occupying its slot while the cook tends other work. Four staffed pans and two independent stock-pot positions are a model configuration, not a verified simultaneous peak. |
| 5. Fryers and staffing | Two separate fryers, three line cooks, one packer/runner, one server and two evening support roles are reported. Fryer yields, support hours, cross-coverage and front-of-house availability are unspecified. | Keep vegetarian and meat loads separate. Give compatible waiting items a shared load only when its capacity and cycle are supported. Apply the same principle to steamer loads. Schedule each worker’s actual tasks and shift availability. Represent a packer helping with plates as competing for time with packing. |
| 6. Advance prep | Curry bases are roughly 75% prepared ahead, rice is cooked through the day, and sauces are kept warm. Standalone tandoor items and appetizers start raw. | Separate portioning, filling, shaping and marinating from the final cook. Use finite batches of shared sauces, compatible proteins, lentils, rice and applicable biryanis. A batch consumes labor and capacity when it is made. A ticket draws stock once and waits for replenishment only when it needs an unavailable component. The 75% estimate gives no measured savings in minutes. |

A practical menu route has three parts:

1. **Prepare shared components.** Forecast demand by hour and ingredient, including prep for the dinner rush. Track portions ready, portions reserved, batch yield, equipment occupied, cook interventions and any limit on how long stock is usable. Keep distinct proteins and sauce finishes where recipes require them. A tandoor batch for sauced curries competes with other work for the same oven and chef. [Restaurant-style tikka masala recipe](https://greatcurryrecipes.net/2012/09/11/chicken-tikka-masala/) · [Tandoor manufacturer’s description](https://beechovens.com.au/product-feature-charcoal-tandoors/) · [FDA Food Code resources](https://www.fda.gov/food/retail-food-protection/fda-food-code)
2. **Fire the order in parallel where possible.** Curry finishing, bread and in-order appetizers have distinct routes and share finite labor. Lay each route out as load, cook, tend and unload where applicable. A cook can perform other work between interventions. Put a steamer or fryer’s elapsed time on the load and charge each portion its own handling. The source used for momo timing describes a basket, so it gives no basis for 12–15 minutes per order in exclusive use of the steamer. [Standardized work combination table](https://www.lean.org/lexicon-terms/standardized-work/) · [Momo recipe](https://www.chevening.org/news/chevening-meals-momo-must-tang/)
3. **Assemble and hand off.** Stage bowls, containers and available sides while food cooks when the workflow permits it. An order is ready when its required components and hands-on assembly are complete. A standard curry at 5–8 minutes and naan at five minutes can reach handoff in 5–8 minutes when both start together and resources are available. Actual labor, queues and stockouts add time where they occur. A wait for naan is time before handoff and contributes no plating labor by itself. Courier wait and travel are outside the kitchen-ready clock.

**Naan handling.** The recipe can start alongside curry. At the bench and at finishing, the chef groups naan that are already waiting and ready for that stage, up to the 12-position wall capacity. A load can start with one naan. The worksheet describes the steps and oven capacity. The app estimates two hands-on minutes at the bench and one at finishing for each group. It assigns one oven position and two baking minutes to each naan. The same chef still handles tandoori meat and curry tikka. [Tandoor manufacturer’s dough and wall-baking instructions](https://www.beechovens.com.au/wp-content/uploads/2022/09/TRN-TBR-TSQ-Installation-and-Operation-Manual_R8_Jul-2022.pdf#page=42)

The audit exposed these specific gaps in the current Indian model:

- **Handoff labor.** The worksheet’s five minutes includes waiting for naan. Indian dine-in now estimates 0.6 hands-on minutes for each dish that needs plating, using the earlier app estimate from page 3. Plating can start when the dishes going on plates finish. Naan already has its own basket finish, and an item prepared at expo uses its own handling step. A ticket still waits for all food, including bread. Actual plating labor has not been measured.
- **Long paths and shared stock.** The deadline formula uses a 60-minute reference made by adding two parallel platter portions. The longest upper-end recipe path in the current Indian menu is 38 minutes before handoff, from the combo’s meat and curry chain. The biryani route also consumes cooked biryani stock and a separate plain-rice portion. Until an included side is evidenced, a cooked biryani batch should carry its own rice once. Batch assembly belongs before sealing, with portioning or any actual finish after. [Deadline calculation](../workflow.py#L499) · [Biryani route](../toast_data.py#L151) · [Asma Khan’s biryani](https://www.greatbritishchefs.com/recipes/chicken-biryani-recipe)
- **Opening inventory and prep time.** A zero-demand Indian forecast starts with an empty pantry and schedules no advance or speculative prep. Actual outstanding ingredient demand can still trigger a batch. Positive-demand runs use the same forecasts and stocking rules, including the modeled opening rice and curry-base inventory. Opening stock amounts and clock coverage remain estimates.
- **Late demand and refusal counts.** The Indian app uses an 8:30 PM seating cutoff and the settled 8:45 PM order cutoff before closing at 9 PM. The December baseline has six non-dine-in orders in the original 8 PM bucket and one delivery recorded in the 9 PM bucket. The model folds the latter into the 8 PM hour and spreads all seven uniformly. In the ten current expected-demand checks, 11 of 53 online refusals are classified as closed intake and 42 as schedule declines. A simulated attempt after cutoff is separate from a capacity refusal and from a later cancel/comp breach. Finer source timestamps would support a better last-hour profile. [Toast aggregates](../app/data/toast_profile.json) · [Full-service checks](automatic_kitchen_validation.json)
- **Handling and portion coverage.** Online baskets are sampled from a pooled sales mix that includes drinks and utensils. These need their own handling roles and timing. The 4.52-item generator mean does not establish the number of hot dishes on a particular ticket or an online basket distribution. The hour-ahead batch forecast currently uses 4.56 as its planning multiplier.

For an isolated handoff comparison, hold the accepted basket and its cooking schedule fixed. For a separate full-service comparison, match incoming offers and show when the accepted basket mix changes. Keep the established intake deadline and user timing limits. Stock planning uses the matching prior-year day as its demand source. The worksheet’s process descriptions guide what gets prepared together. Record unsupported quantities and timing estimates as scenario inputs.


## Preserved kitchen baseline

- 50 seats; service 10 AM–9 PM, Tuesday closed.
- Three line cooks: curry, appetizer and tandoor chefs. Full-time packer/runner and server; evening helper and server/runner. Evening support starts at 5 PM as an implementation estimate.
- One tandoor: 12 bread-wall positions from the restaurant document; eight skewer positions as a commercial-reference scenario. Bread and skewers share one chef, not two ovens. One meat portion per skewer and simultaneous bread/meat use are explicit assumptions; see sensitivity below.
- Four curry burners plus the appetizer burner when free. The steamer and fixed/unusable burner allocations are not additional free curry capacity.
- Two stock-pot positions, one momo steamer position, separate vegetarian and nonvegetarian fryer positions. Fryer/steamer position yields remain estimates; fryers are not interchangeable.
- Curry bases approximately 75% prepared ahead. This describes preparation, not a measured labor discount. Rice is prepared throughout service.
- Tandoor meat: 20–30 minutes from raw. Curry finishing: 5–8 elapsed minutes, approximately 15 minutes for additional steps. Chef time is separated from elapsed cooking time.
- Naan: two minutes shaping/loading per group, two in the oven per naan, and one minute finishing per group. Indian plating uses the earlier prototype estimate of 0.6 minutes per dish requiring plating. Pickup and delivery each use 20 seconds of packing labor after all food and required rice are ready. A full packer-minute can complete three ready tickets. Unresolved-service tickets retain the two-to-five-minute estimate.
- Approximately 90-minute dine-in visits, with at least 20 minutes after food is ready. Seating layout and ordering lag are estimates.


## Toast import and reconciliation

The supplied ZIP contains HTML links. The downloaded CSV and workbooks were read outside the repository. `scripts/import_toast.py` creates `app/data/toast_profile.json`; the app requires no spreadsheet library at runtime.

Import command (requires openpyxl):

```sh
python scripts/import_toast.py /path/to/OrderDetails.csv /path/to/ProductMix.xlsx
```

The anonymous output contains dates, hour/channel counts, guest-count frequencies, item catalog quantities, sales aggregates and input SHA-256 hashes. It omits customer names/contact details, employee names, order IDs, payment identifiers and free-text open-item descriptions. Raw reports should remain outside source control.

Source period: September 1–December 9, 2025. Order Details contains 7,356 unique order IDs, including 119 voided orders. Demand uses 7,237 non-voided orders across 89 observed dates. Product Mix contains 33,215 sold units and $385,927 net item sales. Named item quantities plus the anonymous open-item aggregate reconcile to 33,215. Hierarchical subtotals, modifiers and special requests are not counted as extra dishes.

Payment Details was examined for reconciliation, not imported into simulation demand. It has 7,463 payment rows and multiple payments per order. Payment time is not preparation completion. Order Amount totals exceed Product Mix net sales by the workbook's $420.47 item-refund total; do not treat payment totals as food revenue or profit.


## Origin and service type are separate

| Dining option / evidence | Service | Origin | Classification |
| --- | --- | --- | --- |
| Dine In | Dine-in | In-store when source identifies it | Explicit |
| Blank, In Store source, populated table | Dine-in | In-store | Inferred from table |
| Blank without sufficient table evidence | Unknown | Recorded origin or Unspecified | Unresolved |
| Take Out | Pickup | In-store when identified | Explicit |
| Online Ordering – Takeout / Delivery | Pickup / Delivery | Toast online | Explicit |
| DoorDash – Takeout / Delivery | Pickup / Delivery | DoorDash | Explicit |
| Uber Eats – Takeout / Delivery | Pickup / Delivery | Uber Eats | Explicit |
| Delivery with no identified provider | Delivery | In-store or Unspecified according to source | Explicit service; provider not asserted |

There are two explicit dine-in orders, 1,282 inferred dine-in orders, and 26 unresolved-service orders. Unknown service is retained and modeled as an estimated non-seated, packed ticket; it is not silently counted as dine-in or assigned to a platform.

Origin is sampled from the selected baseline by hour and service type, falling back first to that baseline’s service-type mix and then to the whole period only where the baseline has no examples. It stays attached to the ticket. Platform pickup is not relabeled delivery. Direct delivery is not randomly assigned to DoorDash. No Grubhub historical share is invented; Grubhub remains a demonstration receiver.

All orders share the kitchen. Overload notifications go to every configured mock receiver regardless of which origin contributed most work. The service view shows open tickets by origin and individual source/service labels.


## Demand and baskets

Indian demand uses the same ordinal weekday in the same month of the previous year. For Monday, December 7, 2026 (the first Monday), the baseline is December 1, 2025: 28 recorded dine-in guests, 13 pickup orders and 59 delivery orders. December 8, 2025 is displayed only as a comparison: 19 guests, 10 pickups and 60 deliveries. The baseline supplies volumes, channel-specific arrival patterns, party sizes and order-origin distributions; September Mondays do not contribute to this forecast. No year-over-year growth is added.

If the matching date is missing, the nearest observed same-weekday date in that prior-year month is used and labeled as a fallback. If that month has no matching weekdays, the available weekday average is explicitly labeled as a broader fallback. Missing dates are never treated as zero demand. Tuesdays remain closed under the restaurant document. A single historical day is a scenario anchor, not a validated forecast; two December Mondays cannot establish a seasonal trend or account for weather, holidays and special events.

Timestamp hours before 10 AM or at/after 9 PM are folded into the nearest service hour. Original hour buckets remain in the anonymous file. `Opened` is an arrival proxy, not a kitchen fire timestamp. These are naive local report times; no unsupported UTC conversion is applied.

Observed guest counts are used as a party-size distribution for classified dine-in orders, with four as a fallback. They are POS entries, not verified occupancy. A party is an order, not one order per guest. The model retains one entree and one naan per dine-in guest from the document. Parties too large for the modeled tables may wait and leave; table combining is not modeled.

Online and pickup basket sizes are estimated at 2–8 units with probabilities 10%, 18%, 24%, 22%, 14%, 8%, 4%. This averages 4.52 units. It is a project estimate guided by overall product volume, not a recovered basket distribution. Product Mix does not connect items to orders or channels. Consequently, item frequencies are shared across origins, and the dine-in entree/naan rule means simulated totals need not exactly reproduce whole-report product shares.

The hypothetical dinner stress test explicitly doubles party intensity and triples non-dine-in intensity at 6–6:30 PM. It is not historical evidence and is not the default Indian scenario. The American profile retains synthetic inputs.


## Menu coverage and preparation

Normal orders, explicit recipe selections and pause probes use the same canonical catalog, cooking steps and portion expansion. All 183 named item rows are mapped, including the zero-sales item; only positive quantities are sampled. The 68 free-text open-item rows are represented by one anonymous open-item category. The Menu page shows recipe family, quantity, duration and labor. Source notes and detailed mapping assumptions remain in the technical documentation and recipe data. Catering uses six modeled portions per sold unit as an explicit estimate, except explicit single-piece items and condiments, which retain one sold unit. Combos use a curry, included rice and naan; nonvegetarian combos add a raw tandoor stage. Included combo naan is not added again by the dine-in bread rule. A tandoori platter uses two assorted meat portions that can cook concurrently in separate skewer positions. These contents are estimates.

The generic open-item route is conservative cooked-item work; it can overstate workload for unknown drinks or fees. Drinks, utensils, condiments and desserts have handling work rather than being routed as curries. Included rice is consumed from prepared stock and not automatically counted as a purchased rice item.

Modifiers are not sampled as separate dishes. Their workload effects are currently represented by recipe variation and extra-step recipe families, not an order-level modifier reconstruction. Aggregate modifiers cannot establish actual item combinations.

Shared family estimates include:

| Family | Equipment duration | Labor / method |
| --- | --- | --- |
| Tandoor meats | 20–30 min | 2–3 hands-on min, distributed through cycle; document controls duration |
| Curry finish | 5–8 min; extra-step 12–15 | Recurring attention. Chicken Tikka Masala, Butter Chicken and Chicken Makhani use shared tikka |
| Shared curry tikka | 20–30 min per batch | Eight portions, eight skewer positions, 16 hands-on minutes on the existing tandoor chef |
| Naan | 2 + 2 + 1 min | Bench and finish labor per group of ready naan, up to 12; one oven position per naan |
| Steamed momo | 12–15 min | 2 hands-on min; assumes preassembled raw dumplings |
| Raw-start fried momo | 8–12 min | 2 hands-on; chili finish adds 2–4 elapsed minutes with recurring attention |
| Samosa/pakora | 5–8 min | 2 hands-on; prepared shapes start uncooked |
| Biryani | 20–30 min first pot stage, or 60–90 for lamb/goat; 3 min assembly; 30 min sealed finish | Pot stages belong to a shared preparation batch; 3-minute order finishing remains |
| Lamb/goat curry | 60–90 min pot stage plus curry finish | 6 pot-stage hands-on per estimated shared batch; recurring-attention finishing |
| Dal makhani | 90–120 min pot stage plus curry finish | 8 pot-stage hands-on per estimated shared batch; recurring-attention finishing |
| Chow mein / chili / soup / choila family | 8–12 min | Continuous labor; coarse family estimate |
| Open item | 5–10 min | 3 hands-on; unknown recipe |

Long pot stages produce shared inventory for goat, lamb, black lentils and each biryani protein, rather than occupying a pot for every ordered portion. Batch yield is explicitly estimated at 12 portions; the prior elapsed ranges and batch handling estimates remain. The two existing stock pots and available workers produce the long-cook opening inventory before service. Its start time is computed from the time needed to produce the finite opening pars; it is not cut off after an assumed four hours. The required preparation minutes are recorded in validation. This is a planned preparation schedule, not a measured staffing start time. Opening targets use forecast menu demand, rounded to batch yields; outstanding demand triggers replenishment. Inventory is consumed once at the cooking or handoff stage that needs it. Preparation timing and yields are estimates, not observed Toast facts.

Curry-base and rice stocks still replenish in batches of 40. Standalone tandoor dishes and appetizers cook from raw to order. Advance dumpling assembly, dough preparation and marination remain assumed; their earlier labor is not separately scheduled.

Chicken Tikka Masala, Butter Chicken and Chicken Makhani reserve one portion of cooked curry tikka when the curry finish starts. A batch starts raw, yields eight portions and uses 16 hands-on minutes. It occupies eight skewer positions in the standard configuration. A reduced-skewer sensitivity uses all available positions for the same eight-portion load. One batch is ready at opening. Before intake closes, the stock target covers unreserved work, forecast use over the next hour and one batch of buffer. The forecast extends to two hours between 3 and 5 PM to stage for dinner. It uses the selected service's hourly demand and the three dishes' share of the Toast mix. Each new batch consumes the same tandoor and chef as live work. After the intake cutoff, Indian prep starts a batch only when stock falls short of accepted tickets' ingredient needs. The kitchen removes waiting batches when available stock covers those needs. Batches already cooking finish normally. The model tracks usable portions through the service. It does not model storage temperatures, shelf life or actual waste.

The shared-protein route is a scenario assumption, supported as a possible workflow by [this restaurant-style recipe](https://greatcurryrecipes.net/2012/09/11/chicken-tikka-masala/). Dish-specific seasoning and the supplied curry finish remain part of each order. The model cannot derive the actual kitchen process from Toast or an order-to-door time.

Research references used to fill gaps (not override documented rules):

- [Nepali chicken momo recipe, 12–15-minute steaming](https://www.chevening.org/news/chevening-meals-momo-must-tang/).
- [Asma Khan chicken biryani, sealed cooking stage](https://www.greatbritishchefs.com/recipes/chicken-biryani-recipe).
- [Curry-house cooked-protein workflow](https://greatcurryrecipes.net/2013/05/30/british-indian-restaurant-style-pre-cooked-chicken/): alternative context only; not substituted for the raw-start baseline.
- [Lean Enterprise Institute: separating manual and equipment work](https://www.lean.org/lexicon-terms/standardized-work/).


## Equipment and hands-on scheduling

Equipment stays occupied while food cooks. Workers spend only their available hands-on budget, which can be divided between tasks. A worker never contributes more than one worker-minute per minute. Required loading, checks and finishing must be completed; tasks waiting for attention retain their equipment.

For recurring-attention pan work, the assumption is 15 seconds of chef attention per pan per minute across the entire finishing step, including its handling. There are no additional exclusive setup or unloading minutes. This allows a chef to tend several pans without inventing additional labor. The 15-second value is an explicit modeling assumption, not a measured restaurant fact or a value specified by the source document. Tasks cannot advance past required attention when no eligible worker is available. Fixed cooking durations and raw-start rules remain intact.

The remaining sensitivity assumptions include recurring-attention duration, morning preparation hours, batch yields, tandoor skewer loading/coexistence and synthetic baskets. The results verify the implementation under those assumptions; they do not establish measured restaurant productivity.


## Agent and app control

The agent evaluates resource pressure every five minutes and uses sustained overload to signal Busy Mode. Pausing and reopening use scheduler feasibility instead of pressure percentages: a menu-route probe checks whether any order can still fit, and each actual basket gets its own admission check. Applied provider states change only after acknowledgement.

Both the app and API default to automatic control. Confirmed overload requests Busy Mode. A schedule check that finds no feasible menu route requests Paused. A later feasible route requests reopening, into Busy Mode if pressure has not recovered. Each provider maintains its own applied state. Ordered commands are sent to local status endpoints, applied idempotently, and retried on failure. A pending command does not change the displayed state or block that provider’s orders until applied. Successful providers continue updating if another provider fails.

Order acceptance reads the same per-provider state shown on the cards. Pausing a delivery provider does not pause another provider or Toast’s direct orders. In-store and unresolved orders remain separate. Indian intake closes at 8:45 PM, before the 9 PM service closing; accepted work then finishes. Local cutoff applies independently of pending provider updates.

Capacity notifications and app-control commands are distinct. The notification-only skill remains explicitly scoped to monitor mode; the app’s normal automatic run dispatches both. Monte Carlo applies the identical local command/state transition in process, without HTTP, and uses the same per-origin acceptance rules. No live vendor adapter is implemented.


## Delivery app status

Local intake closes at its cutoff independently of provider acknowledgements. A failed provider closure remains pending and its card retains its last applied state. The dashboard shows one confirmed state per delivery-app connection: **Accepting Orders**, **Busy Mode**, **Paused**, or **Closed**. These are local simulation states, not a live provider connection.

- **Accepting Orders:** new orders remain open, without an active busy interval.
- **Busy Mode:** orders remain open with a selected time extension. DoorDash and Uber Eats use a preparation-time extension; Grubhub uses an ETA extension for Grubhub-managed deliveries, excluding pickup and self-delivery.
- **Paused:** no tested single-item menu route fits the current schedule; controllable online intake stops once the provider applies the command.
- **Closed:** the provider has applied the closure command. Local intake can already be closed while this command remains pending.

The main app uses automatic control with no behavior selector. Confirmed overload enables Busy Mode. Schedule feasibility controls pausing and reopening independently of that pressure signal. Confirmed resource recovery clears Busy Mode. Intake closes 15 minutes before the profile closing time; accepted work continues.

In automatic mode the initial time extension is the modeled clearance estimate rounded up to five minutes (minimum five); it is an estimated timing buffer, not a measured ETA or vendor-prescribed formula. The interval expires at service close or is cleared on recovery. Explicit monitor, fixed-duration busy and pause modes remain available to API tests and research, but are not user choices in the app. Fixed-duration busy mode requires explicit timing parameters. Each local receiver activates its own interval when it applies the Busy Mode command. Recovery clears that interval, and expiration also restores normal timing. Fixed-duration intervals are not automatically renewed. The selected extension is modeled as a platform timing setting; it does not change cooking speed or establish actual courier arrival times. Monitor-only API experiments do not activate Busy Mode or pause orders; this mode is not offered in the app.

Official sources checked December 1, 2026:

- [DoorDash store status](https://help.doordash.com/en-us/merchants/article/what-is-my-store-status): Normal, Busy with added prep time, and Pause.
- [Uber Eats merchant guide](https://merchants.ubereats.com/us/en/academy/storefront/): Busy Mode with fulfillment time and duration, plus separate pause/resume controls.
- [Grubhub Busy Mode Intervals](https://developer.grubhub.com/docs/7tziHSmyEsGZuUXGGr36mT/busy-mode-intervals): timed delivery ETA extensions, automatic expiration and explicit clearing.
- [Grubhub start/stop orders](https://get.grubhub.com/help-center/start-stop-grubhub-orders/): separate order availability controls.

These documents establish provider features. The simulator's overload/recovery triggers are project policy, not provider-prescribed thresholds. Merchant-interface features do not by themselves establish an available or authorized API integration.


## Offline operating policy comparisons

The Indian comparison uses the same offered demand with the current controller and its single task order reference. The American comparison uses the profile's schedule controller and a pressure-only reference. Each comparison uses four fixed samples. Separate full-service checks include two December baselines, hypothetical dinner stress and high-volume draws from expected demand. They report completed work, cancel/comp breaches, refusals by cause, dining-room losses, ready-time tails and closing overrun. Start Service reads optional saved evidence and never runs comparison trials.

Indian baskets are generated before admission, including refusals, with independent per-offer recipe randomness. Playback and offline runs use the same scheduler and controller from opening, even when the selected view begins later. Model and input fingerprints include the arrival sampler and invalidate stale reports.

Indian dispatch keeps active tasks ahead of waiting tasks. Its starting priority uses order age, remaining dependent cooking duration and urgent service limits. Alternate priorities use the time left before the ticket's deadline minus the remaining critical path through handoff. One also considers total remaining hands-on work on the ticket. Labor can overlap, so that total is a ranking input. The projected run checks the actual worker, equipment, dependencies and ingredient constraints.

### Component dependencies and inventory

The Indian catalog carries explicit predecessor indexes for every cooking step. Raw meat precedes curry finishing in the nonvegetarian combo; shaping/loading precedes oven baking and bread finishing. Combo bread is independent of the curry chain, and platter portions are independent skewer tasks. Packing waits for all cooking components. Indian dine-in plating can run while naan finishes. The ticket waits for all dishes and any plating or packing. Recipe duration and scheduling priority use dependent paths, not the sum of unrelated components. Parallel eligibility does not eliminate worker or equipment contention, or guarantee synchronized completion/freshness.

Prepared sauce and slow-cooked ingredients are reserved when their consuming cooking stage can start. Included rice is reserved at plating, packing or the rice item’s existing expo task, according to the route. A shortage does not stop unrelated raw cooking or bread preparation. Unreserved stage requirements drive finite replenishment, including after closing; every ingredient is consumed once. Playback, admission forecasts and experiments use these same dependencies and reservation rules.

### Tandoor resources and sensitivity

[Beech's operating manual, pages 34 and 41–43](https://www.beechovens.com.au/wp-content/uploads/2022/09/TRN-TBR-TSQ-Installation-and-Operation-Manual_R8_Jul-2022.pdf) distinguishes wall-baked naan from skewered meat, describes intermittent skewer supervision/rotation, and gives an approximate example of ten skewers with six chicken pieces each. [Nishi's commercial oven description](https://www.nishienterprise.com/products/restaurant-tandoor-clay-oven) describes wall-baked bread alongside skewered foods, but does not establish this restaurant's skewer count or portions per load. Neither identifies this restaurant's oven; chicken pieces are not customer portions, and these figures do not prove simultaneous maximum bread and meat loads.

The default scenario uses eight meat-skewer positions, twelve bread-wall positions, and one shared tandoor chef. Each meat portion occupies one skewer. Raw meat retains the supplied 20–30 minutes. A combination meal's naan shares handling with other waiting naan and occupies a wall position during baking. The individual bread and ticket states stay linked to their original orders. Shared access is limited by the chef's minute budget. Actual load sizes, handling time per load, thermal recovery and access interference are unmeasured.

Current repeated-service results are in `docs/automatic_kitchen_validation.json`, including maximum waits and the number of tickets taking at least 90 minutes. These results do not establish actual restaurant productivity.

Research trials and playback use the same scheduler and admission checks. Trials apply local app acknowledgements in process; playback verifies local HTTP acknowledgements and retains pending/failed updates. No merchant accounts are connected.

Local Fast playback prepares upcoming snapshots in a bounded queue and renders each five-minute step in order. Pause holds the displayed clock. An outstanding request can finish, and Play can use its queued result.

## American sports grill

Implemented inputs live in `american.py` (`american-v4`). Open 11 AM–10 PM daily; default 180 seats, configurable from 180 to 200. Indian remains the app default. American expected demand is the normal starting scenario; the optional dinner surge doubles party intensity and triples online intensity from 6–6:30 PM.

| Day | Dine-in guests | Direct pickup tickets | Delivery tickets |
| --- | --- | --- | --- |
| Monday | 280 | 100 | 170 |
| Tuesday | 320 | 65 | 95 |
| Wednesday | 320 | 65 | 95 |
| Thursday | 300 | 110 | 180 |
| Friday | 460 | 90 | 120 |
| Saturday | 580 | 75 | 100 |
| Sunday | 520 | 75 | 100 |

These are full-day expected arrival counts before seating and delivery admission checks. Monday/Thursday online emphasis and weekend dine-in emphasis are user decisions; numerical values and Friday's balanced classification are estimates. No growth or historical samples are applied. Parties have 1–6 guests with probabilities 10%, 40%, 15%, 24%, 6%, 5% (mean 2.91). They order 5–12 minutes after seating and remain 30–50 minutes after food is ready. Pickup/delivery tickets contain 1–3 items with probabilities 40%, 45%, 15%. One wing item may contain 6, 12 or 18 pieces.

Each weekday now has separate dine-in, pickup and delivery intensity anchors. Minute-resolution interpolation creates a gradual lunch buildup, afternoon lull, dinner buildup and closing taper, rather than constant intensity within each hour. The exact curves are documented below. The Traffic chart sums the same minute weights used by the sampler, so changing the date or channel changes the actual model and its display together. The all-ticket chart combines expected dine-in parties (guests / 2.91) with pickup and delivery tickets; it does not add guests to tickets. Delivery origins remain equally sampled among three local providers as a scenario allocation, not measured market share.

Fixed line staffing: eight cooks 11 AM–4 PM (four hot, three finishing, one working lead) and fourteen from 4–10 PM (seven hot, six finishing, one working lead). Hot cooks also cover prep; the lead shares hot, finishing and prep duties. Finishing specialists cover sauce, cold assembly and expo. Two packers work before 4 PM and four thereafter. A prep cook assists 11 AM–noon and 3–6 PM. Scheduled kitchen/support labor totals 162 hours: 40 lunch line + 84 dinner line + 10 lunch packing + 24 dinner packing + 4 prep. Staffing stays fixed during each run; the dinner team remains to clear accepted work after closing.

This is an explicitly capacity-designed scenario, not a recovered staffing roster. The declared menu and Thursday peak imply about 6.1 hot and 6.5 finishing worker-equivalents before prep and variability; the 14-person line supplies specialist coverage plus one shared lead. Packing requires about 3.24 hands-on workers and 3.55 occupied positions at that peak, motivating four. The equipment assumptions similarly provide 12 grill positions, six sauce positions and five expo positions against mean offered peak demands of about 9.5, 4.0 and 3.8. These inputs were chosen from workload and station responsibilities, not a desired closing time. Individual worker budgets prevent double-counting the lead.

| Station | Simultaneous positions | Worker skill |
| --- | --- | --- |
| Grill | 12 | hot |
| Fry | 12 baskets in six twin-basket units | hot |
| Cold | 3 | cold |
| Sauce / finish | 6 | cold |
| Expo | 5 | cold |
| Packing | 4 | packing |
| Prep | 1 | prep |

Fryer baskets hold up to 24 estimated two-ounce wing pieces (3 lb). An 18-piece order uses one basket. When a waiting wing task starts, compatible already-waiting wings can share its basket up to that mass limit. Bone-in and boneless are separate; no new food joins an active basket and the scheduler does not wait for future orders to fill one. Ingredient stock must already be reserved for every participant. Each participating order retains its own sauce task, assembly, deadline and handoff. The shared cooking task preserves the sum of all participants' handling labor while counting elapsed basket occupancy once. Finished cooking releases all participant dependencies together; there is no cooked-ahead wing inventory. Other fried items conservatively use one basket per portion; cross-recipe sharing is not modeled. Other recipes run their cooking steps in parallel, then use one minute of expo assembly with 0.6 hands-on minutes. A ticket waits for every item, then uses two minutes of dine-in handoff or packing of two minutes plus 0.5 minutes per item. Packing is fully hands-on. Equipment positions remain occupied until required attention is paid; no worker can spend more than one minute per minute. Dependencies advance on subsequent minute ticks, not instantly within the same tick.

The following times and menu weights are estimates. Each step lists elapsed / hands-on minutes. Wing cooking repeats per basket; sauce finishing is two elapsed / 1.5 hands-on minutes per six pieces, so an 18-piece order requires six / 4.5 minutes of finishing, independently of any shared cooking. Sampling weights are relative, not observed menu popularity. Dine-in samples mains (excluding the sides family) for each guest and adds shared onion rings on 40% of parties with at least two guests. Online baskets sample the entire catalog. All items are represented in playback and experiments.

| Item | Relative weight | Steps (elapsed / hands-on minutes) |
| --- | --- | --- |
| Burger & fries | 12 | Grill: 8 / 2; Fry: 4 / 0.8 |
| Grilled chicken & salad | 5 | Grill: 10 / 2.5; Cold: 2 / 1.5 |
| Fried chicken & slaw | 6 | Fry: 9 / 2; Cold: 1 / 0.8 |
| House salad | 4 | Cold: 3 / 2.5 |
| Bone-in wings · 6 pieces | 12 | Fry: 14 / 2; Sauce / finish: 2 / 1.5 |
| Bone-in wings · 12 pieces | 10 | Fry: 14 / 2; Sauce / finish: 2 / 1.5 |
| Bone-in wings · 18 pieces | 5 | Fry: 14 / 2; Sauce / finish: 2 / 1.5 |
| Boneless wings · 6 pieces | 12 | Fry: 8 / 2; Sauce / finish: 2 / 1.5 |
| Boneless wings · 12 pieces | 10 | Fry: 8 / 2; Sauce / finish: 2 / 1.5 |
| Boneless wings · 18 pieces | 5 | Fry: 8 / 2; Sauce / finish: 2 / 1.5 |
| Cheeseburger | 8 | Grill: 8 / 2 |
| Double burger | 4 | Grill: 10 / 3 |
| Grilled chicken sandwich | 6 | Grill: 10 / 2.5 |
| Crispy chicken sandwich | 8 | Fry: 9 / 2 |
| Chicken tenders | 7 | Fry: 8 / 2 |
| Chicken wrap | 4 | Grill: 10 / 2; Cold: 3 / 2 |
| Chicken quesadilla | 4 | Grill: 10 / 3 |
| Vegetable quesadilla | 3 | Grill: 6 / 2 |
| Chicken garden salad | 4 | Grill: 10 / 2; Cold: 3 / 2.5 |
| Fries | 6 | Fry: 4 / 0.8 |
| Onion rings | 4 | Fry: 5 / 1 |
| Cheese sticks | 4 | Fry: 5 / 1 |
| Loaded fries | 4 | Fry: 4 / 1 |
| Slaw | 3 | Cold: 2 / 1.5 |

Opening prepared inventory: 80 vegetable portions and 120 sauce portions. Vegetable replenishment uses the single prep position for 15 elapsed / 12 hands-on minutes and yields 40 portions. Sauce replenishment uses 10 elapsed / 8 hands-on minutes and yields 60 portions. Each six wing pieces consume one sauce portion (three portions for an 18-piece item); vegetable recipes consume one vegetable portion per item. Outstanding reservations trigger replenishment, including after closing; a multi-basket item cannot reserve partial stock and make inventory negative. These are portioned ingredients, not cooked-ahead wings. Raw proteins are assumed available; this version does not model supplier stockouts or food-safety procedures. The cooking durations are modeling inputs, not food preparation instructions.


## American turnaround, admission and guest behavior

The current specification separates equipment units from basket loads, shares compatible raw wing cooking, assigns specialist station coverage, starts control at opening, and records admission and departure outcomes.

**Basket capacity reference:** [Vulcan LG-series manufacturer manual, page 14](https://www.vulcanequipment.com/sites/default/files/webdam_asset/83514508.pdf) specifies 3 pounds per LG500 basket. The model uses that load and an assumed two-ounce piece mass, giving 24 pieces per basket. Six twin-basket units, product compatibility and every cooking duration remain scenario estimates. The reference does not certify this restaurant or its throughput. The model omits heat recovery, filtration and cleaning downtime; its capacity must be interpreted with those limits. This is not food preparation guidance.

Fryer capacity is intentionally still tested under pressure. At the Thursday peak, offered work requires about 19.1 baskets if no wings share, or 12.0 under perfect compatible filling, versus 12 configured baskets. Actual partial filling and arrivals determine the result; the lower bound is not guaranteed capacity. These bounds describe the declared inputs, not observed production.

Timing constraints are the user's conditional cancel/comp limits and the under-90-minute production guard described below. Pickup has no separate service target or cancel/comp threshold. Delivery travel, seating wait and ordering lag are outside the ticket's kitchen completion time. An active task keeps its equipment and receives required attention before new work. American waiting tasks use the earlier of the ticket's conditional limit (where applicable) and its under-90-minute production deadline, then creation order. Tasks blocked by ingredients or dependencies do not block unrelated work.

American monitoring starts at 11 AM. Every five minutes, the shared admission forecast checks accepted tickets and seated commitments against those same limits without future arrivals. Two consecutive above-budget pressure checks confirm Busy Mode. Pausing and reopening use menu-route schedule feasibility; they do not require additional pressure checks. Resource recovery clears Busy Mode after two checks within budget and without queue growth. Accepted work and its limits are retained after a breach. Each provider applies its own commands; failed reopening does not reopen that provider. Busy Mode does not assume fewer arrivals.

Direct pickup and provider orders use the same order-specific schedule check. Seating assigns the party's ordering delay before checking its planned future order and table commitment. That same delay is retained when seating is accepted. Parties already seated remain commitments in later forecasts. Parties held before seating retain the existing seating-queue rules and remain visible in lost-guest counts. Applied provider states still govern whether an attempt can reach admission; a failed reopening acknowledgement does not silently reopen that provider.

Dine-in and delivery use the user's conditional cancel/comp limits below. Crossing a limit marks recovery required; it does not fabricate a walkout, a cancellation, or an issued comp. Accepted tasks remain in production.

The operational view shows provider states, direct pickup admission, seating holds and lost-guest counts. Detailed completion statistics appear in Results. Unseated guests and refused online attempts are reported alongside completed work; departures after ordering are not tracked. Better completion averages must be evaluated together with refused demand. The service progress bar reaches closing normally; any remaining work displays its ticket count and minutes after closing, rather than an indefinite progress animation.



## American arrival weights

Two primary public reports provide broad context: [Toast's Q3 2025 reservation and dining report](https://pos.toasttab.com/blog/data/solo-diner-reservations-full-service-restaurant-trends) shows dinner reservations concentrated around 5–7 PM and weekend reservation strength. [DoorDash's 2024 US ordering report announcement](https://about.doordash.com/en-us/news/new-data-from-doordash-showcases-latest-trends) describes dinner and Friday/Saturday ordering peaks. Reservations are not all walk-in transactions, provider users are not this restaurant, and these sources do not provide its 21 channel/day curves. No published percentage is transplanted as measured restaurant demand.

Relative intensity anchors below occur at each hour's midpoint (11:30 AM through 9:30 PM). They are weights, not measured percentages. Linear interpolation connects them, starting at zero at opening and tapering to zero at closing. Normalize the minute weights once per channel/day. The actual service ticks sample minutes 1–659; the unsampled opening instant has zero mass. Summing the minute weights in each clock hour yields the displayed hourly shares. Thus the expected whole-day arrival total is preserved, without whole-hour rate jumps. Actual arrivals remain stochastic; admission may refuse offered demand.

| Day | Channel | Intensity weights, 11:30 AM → 9:30 PM |
| --- | --- | --- |
| Monday | Dine-in | 4, 12, 10, 5, 3, 6, 15, 22, 15, 6, 2 |
| Monday | Pickup | 3, 8, 6, 3, 3, 8, 19, 24, 16, 7, 3 |
| Monday | Delivery | 2, 6, 5, 3, 3, 7, 18, 25, 19, 9, 3 |
| Tuesday | Dine-in | 4, 14, 12, 5, 3, 6, 14, 21, 14, 5, 2 |
| Tuesday | Pickup | 4, 12, 9, 4, 3, 7, 18, 22, 14, 5, 2 |
| Tuesday | Delivery | 2, 8, 7, 3, 3, 7, 19, 24, 17, 7, 3 |
| Wednesday | Dine-in | 4, 13, 11, 5, 3, 7, 15, 21, 14, 5, 2 |
| Wednesday | Pickup | 3, 11, 8, 4, 3, 8, 19, 22, 14, 6, 2 |
| Wednesday | Delivery | 2, 7, 6, 3, 3, 8, 20, 24, 17, 7, 3 |
| Thursday | Dine-in | 3, 11, 10, 5, 3, 6, 14, 22, 17, 7, 2 |
| Thursday | Pickup | 3, 8, 6, 3, 3, 7, 18, 24, 17, 8, 3 |
| Thursday | Delivery | 2, 5, 5, 3, 3, 6, 17, 25, 20, 10, 4 |
| Friday | Dine-in | 3, 9, 8, 4, 3, 6, 13, 20, 21, 10, 3 |
| Friday | Pickup | 3, 9, 7, 4, 3, 6, 16, 22, 19, 8, 3 |
| Friday | Delivery | 2, 6, 5, 3, 3, 6, 16, 23, 21, 10, 5 |
| Saturday | Dine-in | 5, 11, 14, 10, 7, 7, 12, 16, 11, 5, 2 |
| Saturday | Pickup | 4, 10, 12, 8, 5, 6, 15, 19, 13, 6, 2 |
| Saturday | Delivery | 3, 8, 10, 7, 5, 6, 16, 21, 15, 6, 3 |
| Sunday | Dine-in | 6, 14, 16, 11, 8, 9, 14, 13, 6, 2, 1 |
| Sunday | Pickup | 5, 12, 13, 8, 5, 9, 19, 17, 8, 3, 1 |
| Sunday | Delivery | 3, 9, 10, 7, 5, 10, 21, 20, 10, 4, 1 |


## User-specified cancel / comp limits

User requirements: dine-in **45–75 minutes**, depending on seated tables and the ordered dish's preparation time; delivery **60–90 minutes**, depending on how busy that time of day is and the ordered dish's preparation time. These are recovery thresholds, not normal service targets. The clock starts at accepted order creation. Kitchen readiness ends the modeled wait; delivery travel after kitchen handoff is outside this kitchen model.

Implementation interpolation: `lower + (upper − lower) × (busyness + preparation_fraction) / 2`, rounded to minutes. Equal weighting and normalization are implementation choices; the ranges and conditioning factors come from the user. The result is fixed at acceptance, so later backlog cannot extend it.

- Dine-in busyness is occupied tables divided by available tables, measured when the ticket is created. It counts tables, not guests or seats.
- Delivery busyness is the selected date/profile's delivery arrival intensity at acceptance divided by its peak intensity, capped at one. Indian uses the displayed hourly demand shares; American uses its underlying minute arrival curve. The existing dinner-rush arrival multiplier applies during that window.
- Preparation is the longest dependency chain through the ordered ticket's tasks and handoff. The current Indian normalization denominator sums menu recipe steps, including parallel platter portions, as noted in the audit. The app estimates actual readiness by running the station schedule. For recipe duration ranges, the upper end defines the menu norm and the actual ticket uses its sampled preparation time.
- Pickup and Unknown receive no new cancel/comp threshold.

The check runs every production minute. Readiness exactly at the limit is within it. An unfinished ticket after the limit is counted once as **Cancel / comp needed**, remains flagged after completion, and retains all accepted work. No cancellation/comp split, guest departure, payment or refund is inferred. Results show this count separately from production completed and from covered dine-in/delivery tickets completed within their limits.

Both profiles use these limits for admission and scheduling. Accepted-order projections apply the same constraints and task priorities as production. Each provider applies intake changes independently.


## Schedule-based admission

For an incoming basket, forecast the kitchen with accepted commitments alone and with those commitments plus the proposed basket. These forecasts include finite staff, equipment, dependencies, stock and replenishment. Seated parties that have not ordered are included with their planned baskets/order times in both forecasts. The forecast releases tables at modeled departure times before calculating the occupied-table count for new dine-in tickets. Future new arrivals are not included. Forecast copies do not consume live random draws, reserve live stock, change tasks or issue platform commands.

Accept only when the new order can finish within its conditional service limit and the user's under-90-minute production guard. Covered dine-in/delivery use their fixed cancel/comp limits; pickup/unknown get no invented cancel/comp deadline, but the production guard still applies. New work may not make an on-time accepted commitment late. When a commitment is already projected late, new work may not delay it further. A forecast that cannot establish completion within its horizon cannot establish admission feasibility.

When an Indian basket or a party about to be seated fails under the current task order, test the other dispatch priorities. The first passing schedule becomes the production priority when the new work is accepted. A provider availability probe can test alternatives without changing the production priority. At intake cutoff the controller compares finish times for accepted commitments and switches if another order of tasks reduces the latest projected finish or, on a tie, the sum of finish times. The same commitment protections apply. This is a bounded search over three dispatch priorities. Future demand and other schedules can produce different throughput.

A rejected basket alone does not pause every app. Every five-minute control check probes distinct single-item menu routes against the same commitments. If any fits, apps can remain accepting (or Busy Mode), and every actual multi-item basket still receives its own test. Pause only when no such menu route fits; request reopening at the next check that finds capacity. Single-item probes test possible spare capacity, not a claim that all typical baskets fit. Provider acknowledgements remain independent; pending/failed updates retain the last applied state.

Workload pressure still supports Busy Mode and bottleneck visibility. It no longer closes admission simply because unfinished work exceeds a 15-minute budget. Refusals are separately counted as schedule declined, provider unavailable, or after intake closed. Accepted work is never deleted. Rejection counts are not percentages selected by a target or capped to look better.

Limitations: preparation and order-time forecasts are model estimates. Seated-party baskets are known in this prototype's generated demand; real deployment would need a forecast until guests order. New arrivals, changes in staff/recipes, forecast error and discrete scheduling can still produce later breaches. Dining-room losses are reported alongside online acceptance so improvement cannot be claimed from online counts alone.

Completion estimates and admission share the same projection of accepted tickets and seated commitments. Informational estimates can project up to 24 hours; admission uses a 90-minute horizon and the under-90-minute ticket guard. Neither includes new future arrivals. Experiments always measure the full service from opening through kitchen clearance, including overload minutes. Backlog at intake cutoff and backlog at restaurant closing are separate fields. Service validation records the last ticket’s ready time and kitchen clearance separately. Departures after ordering remain untracked, represented as null rather than zero in experiments.
