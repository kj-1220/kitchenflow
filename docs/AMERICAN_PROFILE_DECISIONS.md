# American profile requirements

## User requirements

- A large anonymous sports grill, supporting exploration of online-heavy demand. Indian remains the primary evidence-backed classroom case.
- Online-heavy Mondays and Thursdays; dine-in-heavy weekends.
- Focus on shared kitchen capacity, finite workers/equipment, preparation, queues and completion. Do not broaden into financial analysis.
- Keep timing details collapsed; show admission actions, lost demand and applied app states. Preserve accepted work when guests leave.
- Use the same scheduler and control policy for playback and experiments. All Day is the American default; later views carry earlier work forward.

## Implementation assumptions

The current numerical inputs are in `american.py` and documented in [MODEL_REFERENCE.md](MODEL_REFERENCE.md): seats, staffing, equipment positions, arrival counts/curves, menu weights, baskets, cooking/handling durations. Those existing inputs are scenario estimates, not historical evidence or user-approved numerical requirements. Existing code does not make an assumption correct.

The user separately specifies conditional cancel/comp limits of 45–75 minutes for dine-in and 60–90 minutes for delivery. Their interpolation is documented in the model reference. Do not add fixed channel service targets. Pickup has no separate service target or cancel/comp threshold; the user’s under-90-minute production requirement applies to all tickets.

The provider connections are local. No merchant account is connected. Refused demand and incomplete or delayed service must remain visible. Passing software checks does not validate restaurant performance.

## Current evidence

Admission checks actual order schedules against accepted commitments and the user-specified conditional cancel/comp limits. Paired comparisons retain the previous pressure controller only as a reference. [Browser validation](browser_validation.json) checks controls, provider failures, recovery and completed service. Neither establishes mathematical optimality or real-world productivity.

Follow the user's instructions and [AGENTS.md](../AGENTS.md). Earlier assistant proposals and reports are not sources of requirements.
