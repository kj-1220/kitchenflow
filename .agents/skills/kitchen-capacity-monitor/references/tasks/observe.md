# Observe

Use this task to establish the current session without modifying it.

1. Read the caller's intent: inspection, pending-delivery processing, or a bounded simulation.
2. Use the supplied session UUID. If none exists and the caller requests a demo, the runner can create an isolated session. For an existing-session inspection with no ID, request the ID rather than guessing or reusing another user's run.
3. Run `run_cycle.py observe --session SESSION_ID`. The runner gets a current local snapshot and validates its shape before interpreting it.
4. Carry forward only the modeled time, step, kitchen state, resource pressures, transition records, and provider receipt IDs. Do not copy full guest/ticket data into reasoning or reports.

Occupied tables and guests describe service context; unfinished dish work and constrained resources determine capacity.
A simulation timestamp is not a fresh observation from a real restaurant. Missing, nonfinite, or incompatible data is an invalid observation, not a normal kitchen.

For the intended production input, read [Toast source contract](../toast.md). Toast order updates supply observed demand; recipe/resource mapping supplies estimated work. Keep POS facts, operational estimates, and unknowns distinct. No live Toast adapter is implemented in the current runner.

Next: [Evaluate](evaluate.md). For schema details, read [tool-contracts.md](../tool-contracts.md).
