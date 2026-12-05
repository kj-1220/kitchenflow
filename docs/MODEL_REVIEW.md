# Kitchen timing results

## Resource and handoff checks

| Station | Checked behavior |
| --- | --- |
| Indian packing | With four ready tickets and one available packer, the first three completed in the same simulated minute. The fourth completed in the next minute. A ticket uses 20 seconds of packing labor. |
| Indian dine-in handoff | Two curry dishes used 72 seconds of plating labor and two portions of rice. Plating finished before the accompanying naan, and the ticket became ready when the bread finished. |
| Indian naan | A waiting group used two minutes at the bench and one minute at finishing. Its 12 breads occupied 12 wall positions during baking. A later bread waited for a subsequent group. |
| Indian tandoor | The opening tikka batch and service replenishment use the existing chef and eight skewer positions. The three sauced chicken curries use the same finite stock and retain individual finishing work. Standalone tandoori items start raw. |
| Indian steamer and fryers | A steamer load held up to seven waiting portions of the same momo. A fryer load held up to three of the same appetizer and kept each portion’s handling time. In the admission fixture, the vegetable momo missed its limit and a chicken momo fit by joining waiting chicken. |

## Matched services

December 7, 2026. Each pair used the same arrival times, party sizes, offered baskets and online sources. The expected-demand runs used seed 42. The dinner surge used seed 812. Completed tickets include dine-in and online orders. Refusals in the table count online offers. Kitchen clearance includes all outstanding kitchen tasks and is reported at the five-minute capacity check.

| Service | Version | Online offers | Completed tickets | Online refusals | Cancel / comp | Kitchen cleared |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Indian expected demand | Recovered | 64 | 72 | 0 | 0 | 9:00 PM |
| Indian expected demand | Current | 64 | 72 | 0 | 0 | 9:00 PM |
| Indian dinner surge | Recovered | 95 | 95 | 16 | 0 | 9:00 PM |
| Indian dinner surge | Current | 95 | 103 | 5 | 0 | 9:15 PM |
| American expected demand | Both | 234 | 340 | 0 | 0 | 10:00 PM |

The last ticket in the expected Indian run finished at 8:50 PM, eight minutes earlier. In the Indian dinner surge, eight guests left before seating in the current run, compared with zero in the recovered run. The admitted Indian baskets changed under surge demand. Both American runs had seven guests leave before seating and the final ticket was ready at 9:43 PM.

Across 12 [full Indian service checks](automatic_kitchen_validation.json), 1,009 tickets completed and 5 of 851 online offers during intake were refused. Another 12 attempts arrived after the order cutoff. The longest completed ticket took 86 minutes, the latest kitchen clearance was 9:25 PM, and no ticket reached the cancel/comp limit. These are software outcomes under estimated handling, arrival and equipment assumptions. [Browser checks](browser_validation.json) record visible service states and per-app recovery.
