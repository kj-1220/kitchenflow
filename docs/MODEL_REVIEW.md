# Indian kitchen timing results

## Recipe and station capacity audit

The audit ran all 184 Indian routes and 24 American routes with three same-item tickets competing for capacity. It exercised pickup, delivery, and all 110 dine-in entrée routes, then used larger groups of actual tickets to check each station's configured capacity. A separate stockout check exercised the prep routes. These checks verify the modeled behavior. They use the catalog's declared routes and portions.

In the Indian dinner-surge replay before the naan change, tandoor labor drove nine of the 25 pressure readings from 6 to 8 PM. Its chef was fully occupied for all 120 minutes. Packing drove the highest reading even in that original run. In the current replay, the highest reading was 5.07× at 6:35 PM. The gauge counted 20 pending packing tasks, including three ready to pack. There was also a real packing queue. A three-naan pickup finished cooking at 6:40 PM and at that point had all food and ingredients ready. Its packing started at 8 PM.

| Station | What the scheduler ran and where capacity was constrained |
| --- | --- |
| Tandoor wall, bread bench and bread finish | Actual naan tickets filled all 12 wall positions in the capacity check. The surge reached eight, and no bread with its preceding work complete waited on wall space in that replay. Tandoori Roti, Lachcha Paratha and Aloo Paratha have the same three-stage route as naan but still run their bench and finish work one piece at a time. Poori and Bhatura go from the bench to the vegetarian fryer. |
| Tandoor skewers | Raw tandoori portions used all eight modeled positions in the capacity check. Each curry-tikka replenishment needs all eight positions. In the surge, a batch queued at 7:10 PM and started at 7:37 PM. For 26 of those minutes, one raw portion occupied a skewer and seven positions were open. Current stock covered outstanding curry tikka needs throughout the 6–8 PM window. |
| Indian momo steamer | Vegetable and chicken steamed momo each take the only steamer position for a full cycle per serving. The longest wait from entry to start was 64 minutes in the surge. |
| Indian fryers | Eleven recipes use the vegetarian fryer and nine the nonvegetarian fryer. Each fryer has one modeled load. Each portion takes a separate cycle. The longest waits to start in the surge were 30 minutes and 19 minutes, respectively. The source provides separate fryer units. Usable loads per cycle are unmeasured. |
| Curry and appetizer burners | Four main curry pans run together. The fifth burner can be borrowed only when the appetizer burner is empty and the entire appetizer group has no unfinished work. Four active curry pans can already consume the designated curry chef's full minute. One appetizer pan can run while the steamer and fryer cycles are underway. |
| Stock pots and prep | Two Indian pots can produce different components simultaneously. Only one batch of a given component can be pending. In a check with 13 lentil portions needed and a 12-portion yield, the second pot stayed available and the second batch waited until the first finished. American prep uses one configured position and finite vegetable and sauce batches. |
| Indian expo and packing | Two expo positions worked in parallel. One modeled packer works one ticket at a time. The pressure chart includes accepted work that will need packing after the food finishes. |
| American line | Checks reached 12 grill positions, 12 fryer baskets, three cold positions, six sauce positions, five expo positions and four packing positions. Compatible wings shared basket loads. Fries, onion rings, cheese sticks, tenders and the other non-wing recipes still allocate one full basket per serving. |

Published equipment specifications establish comparison loads. The owners’ worksheet identifies a burner for the momo steamer and separate vegetarian and nonvegetarian fryers. The installed appliance models and load sizes are unknown.

- Pradeep lists 49 momo per cycle in seven baskets for its tabletop steamer. Hytek lists 100 momo per batch for its compact four-tray cabinet. These are examples of multi-serving equipment. A modeled load should use compatible servings and track dumplings per serving separately from the steamer count. [Pradeep tabletop steamer](https://pradeepaeonic.com/product/momo-steamer/), [Hytek steamer specifications](https://www.hytekfoodequipment.com/food-steamers.html)
- Vulcan recommends 2.5–3.5 lb per basket on the listed gas-fryer models. Pitco rates its smaller SELV14 and SELV14T at 1.5 lb per basket and lists multiple basket configurations on some fryers. Monsoon Kitchens specifies a basket layer for its vegetable samosas. A weight limit and the single-layer footprint constrain a modeled load, and the vegetarian and nonvegetarian units remain separate. [Vulcan operator manual, page 12](https://www.vulcanequipment.com/sites/default/files/webdam_asset/83514577.pdf#page=12), [Pitco operator manual, page 17](https://www.pitco.com/wp-content/uploads/2022/03/L20-406.pdf#page=17), [Pitco basket options](https://www.pitco.com/products/baskets/), [Monsoon Kitchens samosa specification](https://www.monsoonkitchens.com/products/large-vegetable-samosas/)

## Dinner surge and closing prep

In a December 7 all-day dinner surge replayed in the local browser, the one-at-a-time naan route used 88 tandoor-chef minutes from 6 to 8 PM. With shared naan handling, that fell to 45 minutes, and oven occupancy reached eight naan at once instead of one. Over those two hours, 50 naan went into the oven instead of 29. The peak naan bench queue fell from 17 to eight, and the peak total open tickets rose from 22 to 23. With the same demand draw, the service completed 83 tickets instead of 79, accepted 72 of 88 online attempts instead of 69, and cleared at 9:15 PM instead of 9:20 PM. The comparison uses estimated handling time per group.

The service previously started an unnecessary eight-portion tikka batch at 8:47 PM even though six finished portions covered the three still needed. It also started a 40-portion curry-base batch with enough stock for accepted work. The corrected service removed those two batches and completed the same 79 tickets. The final tandoori chicken started at 8:49 PM instead of 9:12 PM, and its ticket was ready at 9:16 PM instead of 9:37 PM. The app reported the kitchen clear at 9:20 PM instead of 9:40 PM. The peak dinner queue remained at 22 open tickets.

## Dine-in handoff

The restaurant worksheet's five-minute handoff included waiting for naan. The model now uses the worksheet's earlier estimate of 0.6 minutes per dish requiring plating. Bread finishes separately, and the ticket is ready once all food and handoff work is complete.

With the same two curries, two naan, prepared ingredients and ten minutes of existing naan bench work, plating fell from 5 to 1.2 hands-on minutes. The naan was ready at minute 16 in both runs. Before the correction, plating followed naan and the ticket was ready at minute 21. With plating running alongside bread production, the ticket was ready at minute 16.

Four matched services replayed the same demand, offered baskets and online sources to isolate the handoff change. Completed tickets rose from 308 to 313, and online attempts that were not accepted fell from 44 to 41 of 306. One dinner surge had one additional online attempt that was not accepted. Across the [12 current full-service checks](automatic_kitchen_validation.json), the longest accepted ticket took 88 minutes, the latest kitchen clearance was 9:20 PM, and none triggered the modeled cancel or comp limit.

## Shared tikka preparation

Chicken Tikka Masala, Butter Chicken and Chicken Makhani now draw from a common cooked tikka inventory and finish individually on the curry burner. The three menu entries account for 6,386 Toast units, about half the recorded curry volume. The owners' document gives 20–30 minutes for tikka cooked from raw and asks whether tikka used in these curries is cooked ahead. Shared prep is an approved prototype assumption. It uses the existing tandoor and chef, with raw starts for standalone tandoor items and appetizers.

The tested batch yields eight portions and occupies eight modeled skewer positions for 20–30 minutes. The opening batch and forecast replenishment consume real kitchen time in the model. In 16 isolated draws per dish, the median from order to packed went from 36 to 11 minutes when cooked tikka was available and there was no other order in the queue. This is an estimate of kitchen time. Courier time is outside the model.

Ten paired expected-demand services used the same dates, offered orders, menus, equipment and control policy. The comparison changed where the three curries' chicken is cooked and used the same handoff timing in both runs. It includes two high-volume draws.

| Measure | Raw tikka per order | Shared tikka batches |
| --- | ---: | ---: |
| Mean ready time, averaged across services | 44.3 min | 33.9 min |
| Completed tickets | 724 | 772 |
| Online attempts refused | 100 of 699 | 53 of 699 |
| Dine-in guests left before seating | 29 | 26 |
| Latest final ticket | 10:05 PM | 9:38 PM |
| Cancel / comp breaches | 0 | 0 |
| Tickets at least 90 minutes | 0 | 0 |

The service that previously finished its last ticket at 10:05 PM finished at 9:10 PM with shared prep. Its online refusals fell from 10 to 8 of 82 and completed tickets rose from 81 to 83. Across two separate hypothetical dinner surges, the latest final ticket moved from 9:51 PM to 9:42 PM and refusals fell from 44 to 35 of 164. The longest individual ticket across the 12 shared-prep services was 88 minutes.

In the isolated study, four-portion batches caused shortages and three tickets reached 90 minutes. The eight-portion route left up to 20 portions in stock at closing. With an 8–10 minute curry finish instead of 5–8, the expected-demand tests averaged 36.2 minutes per ticket and the last ticket finished as late as 9:41 PM. The results show the importance of batch sizing and the actual finish time. They estimate performance under a modeled workflow.

[Current full-service checks](automatic_kitchen_validation.json) include batch counts, inventory remaining, refusal causes and the final ticket's ready time. [Browser checks](browser_validation.json) record controls, completed services and provider recovery.
