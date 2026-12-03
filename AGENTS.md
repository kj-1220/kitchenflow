# KitchenFlow project requirements

These summarize the user's established requirements. Apply them to future changes.

- Align with the class assignment: a real workplace problem, a small working prototype, AI instruction iteration and a ten-minute presentation. Indian is the primary evidence-backed case; American supports exploration of online-heavy demand. Explain actual scheduling/control decisions without claiming mathematical optimality or making detailed restaurant reconstruction the main deliverable.
- The current kitchen-capacity-monitor skill is the user's v1 artifact. Preserve it; v2 will be developed after the app is finished. Keep the skill workflow distinct from the app's runtime and retain actual app-building prompts for the assignment's prompt submission.

- Do not retain archives of superseded assistant decisions, stale model reports, or session handoffs. Remove obsolete outputs and their references when replacing them. Preserve the v1 skill and actual assignment prompts. Prior assistant prose is not evidence or user authorization; distinguish user requirements, source facts, implementation assumptions, and current measured outputs.

- Keep the app documentation focused on current behavior and usage. Detailed parameters belong in `docs/MODEL_REFERENCE.md`; change history, rejected approaches, archived results and session handoffs do not belong in the reader-facing guide.

- Before changing the American profile, read `docs/AMERICAN_PROFILE_DECISIONS.md`. Its confirmed direction is a large anonymous sports grill with online-heavy Mondays/Thursdays and dine-in-heavy weekends. Numerical proposals are assumptions, not historical evidence or implemented behavior.

- Service headings and hours must match the selected time range: All Day uses profile opening/closing; Afternoon is 2–5 PM; Dinner starts at 5 PM. American defaults to All Day and Indian to Dinner. Afternoon pauses without closing intake or discarding work; later starts carry earlier kitchen work forward. American weekday/channel arrival curves and displayed hourly charts must use the same underlying rates. Validate rendered labels and chart collisions, not only page overflow.
- American timing must affect decisions, not become a large passive scoreboard. Keep timing details collapsed, show admission actions and lost demand, and preserve accepted work when guests leave. Do not present software checks as proof that long waits are realistic.
- Focus on kitchen capacity, chef multitasking, equipment occupancy, preparation, queues and completion times. Delivery-app controls respond to kitchen conditions. Do not broaden the project into ROI, employee pay or financial analysis.
- Use **Kitchen Monitor** in navigation and **Start Service** controls. Do not add a large page-title banner or restaurant-details subtitle above the operational content. Do not use “Simulation” or “Demo” as presentation headings or operational-interface labels.
- The audience is unfamiliar with the implementation. Show actual app states prominently: Accepting Orders, Busy Mode, Paused and Closed. Show the agent acting; do not substitute receipt counts or long explanations for visible behavior.
- The agent chooses its response automatically. Do not reintroduce an Agent behavior selector in the normal app workflow.
- Do not display random seeds, debugging parameters, “Demo only” or mock-receiver terminology in the operational interface. Keep the local-versus-live integration boundary accurate in technical documentation; never imply actual merchant accounts are connected.
- Do not use real restaurant names or identifying links in the app, generated guides, bundled evidence, or published source-document copies.
- Ask for the kitchen on first visit and restore the last selected kitchen and service settings on refresh. Use December 7, 2026 as the initial date. Match demand to the same ordinal weekday in the same month of the prior year: December 1, 2025 is the baseline, December 8 is comparison-only. Do not silently pool September Mondays into that forecast or add growth.
- Keep the established Indian intake cutoff of 8:45 PM before the 9 PM closing time. Treat it as a settled operating decision in simulations and comparisons.
- Toast supplies demand, menu popularity and order-origin evidence. Preserve the distinction between origin and service type, and disclose inferred or unresolved classifications. Do not invent a historical Grubhub share.
- Preserve the restaurant document's staffing, equipment, cooking durations, raw starts for standalone tandoor dishes and appetizers, and included naan/rice assumptions. For Indian Chicken Tikka Masala, Butter Chicken and Chicken Makhani, use the approved shared tikka batch scenario with the existing tandoor, cook time and chef. Separate elapsed equipment occupancy from hands-on work. Chefs can tend multiple tasks while respecting finite worker budgets.
- Treat appropriate long-cook preparation as finite shared batches and inventory, not a fresh multi-hour pot per customer. Clearly identify estimated attention intervals, yields and equipment footprints in documentation.
- Keep the full menu represented in the Monte Carlo model. Playback and experiments must use the same scheduler and control policy.
- This is a school project. Kitchen observation is not a prerequisite. Do not claim that passing software tests validates restaurant performance.
- User-specified cancel/comp ranges: dine-in 45–75 minutes, conditioned on seated tables and dish preparation time; delivery 60–90 minutes, conditioned on time-of-day busyness and dish preparation time. Do not replace these with survey-derived cancellation distributions. Do not add fixed channel service targets; pickup has no separate service target or cancel/comp threshold. The user’s under-90-minute production requirement applies to all tickets.
- Evaluate handoff work on the same tickets before comparing full services where admission can change the ticket mix. The user declined the proposed menu-wide longest-path change.
- Never hide a bad model result by discarding accepted tickets, imposing a cosmetic closing cutoff, or tuning undocumented capacity just to reach a preferred completion time.
- Before calling an app fix complete, verify the actual browser controls, visible state changes, recovery and a full service run. Test pending/failed per-app updates rather than assuming a sent message changed app state.

Current explanations: `docs/MODEL_AND_DATA.md`. Current validation: `docs/automatic_kitchen_validation.json` and `docs/browser_validation.json`. Regenerate the HTML guide with `uv run --no-project --with Markdown python scripts/render_docs.py` after source changes.
