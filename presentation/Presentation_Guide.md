# KitchenFlow presentation guide

A ten-minute presentation centered on the workplace problem, the AI instructions and a small working prototype.

## 1. Operational problem — 3 minutes

Dine-in, pickup and delivery orders compete for the same cooks, equipment and preparation. Extending a quoted time does not create capacity or necessarily reduce incoming volume. The workplace problem is coordinating kitchen workload with online ordering availability and timing.

Explain the current process and the consequences: growing queues, waits and pressure on kitchen staff. State the desired outcome: detect sustained overload, coordinate intake and reopen after recovery while preserving accepted orders.

The Indian case is the primary example: restaurant constraints and historical Toast demand anchor it, with missing production inputs explicitly estimated. The American case is an optional online-heavy what-if scenario, not a second historical dataset. Its kitchen configuration is a documented scenario estimate; show refusals and timing misses alongside completed work. It does not establish a measured restaurant design.

## 2. AI instructions and iteration — 3 minutes

The current [kitchen-capacity-monitor skill](../.agents/skills/kitchen-capacity-monitor/SKILL.md) is the user's v1 instruction artifact. Preserve it. The user will develop v2 after finishing the app; v2 is not yet available and should not be presented as completed.

Show how v1 structures observation, evaluation, notification and verification. Explain that the skill directs a coding assistant's bounded workflow; it is not the background runtime of the web app. The app executes its own deterministic scheduling and automatic control rules. The current skill's notification-only scope is narrower than the app's control workflow.

For the required prompt submission, retain v1, later include the actual v2, and explain specific changes and why they improved the operational solution. Include the actual app-building request or conversation excerpts where available: a monitoring skill alone does not show the assignment's prompt asking AI to generate the prototype. Do not label v1 as the original development prompt unless it actually was. Export the final prompt materials to PDF when v2 is ready.

Potential lessons to explain using the real iteration record: guests are not tickets; equipment time differs from cook attention; shared preparation is finite; requested app changes can fail; shorter waits may hide more rejected orders. Describe only changes actually present in the compared artifacts.

## 3. Working prototype — 3 minutes

Use the default Indian service on December 7, 2026. Start with `uvicorn main:app --host 127.0.0.1 --port 8000`, open Kitchen Monitor, and press **Start Service**. Use **Pause** to explain a change and **Play** to continue. Show:

1. Shared kitchen work and the limiting resource.
2. The Kitchen Status reason and delivery-app cards.
3. The states this run actually reaches. A normal service may use Busy Mode without fully pausing. Distinguish requested states from confirmed per-app states.
4. Completion and online attempts not accepted. Read waits and lost demand together.

Use the captured images if live playback takes too long. The Paused and Recovery images come from a separate controlled test with 120 minutes of added packing work; identify them as capacity-test examples, not outcomes guaranteed in normal service. Menu, Kitchen and Traffic provide optional supporting evidence. Repeated trials are further exploration, not required for the walkthrough. Use the American case only if time allows to explain why online-heavy demand can strain a kitchen even with empty tables.

## 4. Lessons and limits — 1 minute

AI helped build and revise a prototype, but required explicit operational constraints. KitchenFlow uses capacity-aware scheduling and rule-based intake control; it does not establish a mathematically optimal policy. The prototype demonstrates local control behavior, not live Toast or delivery-platform integration. Passing checks verifies software behavior, not measured restaurant productivity.

Keep the discussion focused on kitchen decisions. More equipment detail or a larger experiment is useful only when it helps explain those decisions. Financial analysis, real restaurant identities and a production integration are outside this presentation.

## Source materials and backup images

- [Actual app-building prompts](../details/APP_BUILD_PROMPTS.md)
- [App guide](../docs/MODEL_AND_DATA.md) and [source boundaries and assumptions](../docs/MODEL_REFERENCE.md)
- [Current findings and limitations](../docs/MODEL_REVIEW.md)
- [Browser verification](../docs/browser_validation.json)
- [Setup](assets/workflow.png), [Busy Mode](assets/capacity-overload.png), [Paused](assets/live-service.png), [Recovery](assets/capacity-recovery.png)

Indian intake closes at 8:45 PM; accepted work continues. Use the displayed run states instead of a fixed rehearsal timetable.
