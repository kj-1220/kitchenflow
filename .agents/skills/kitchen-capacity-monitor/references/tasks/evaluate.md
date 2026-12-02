# Evaluate

Use the deterministic KitchenFlow state machine; do not ask the language model to invent a threshold or recompute a queue from ticket count.

The backend compares incoming and unfinished resource requirements with a 15-minute cook/equipment budget. Excess pressure plus growing unfinished work must persist over two checks. Recovery requires incoming and unfinished work within capacity, without growth, over two checks. These remain prototype assumptions, not a calibrated restaurant policy.

The runner preserves the backend's committed state:

- NORMAL / WATCHING: normal notification state; WATCHING alone is not an overload transition.
- OVERLOADED / RECOVERING: overload remains committed until recovery is confirmed.
- Only explicit NOTIFY events authorize new local notification payloads.

Pass stable notification IDs and their exact validated payloads to the notification task. Never manufacture a NORMAL message from a single declining queue or an OVERLOADED message from a single pressure reading.

`cycle --advance` asks the backend for one step with automatic delivery disabled for that request. The backend evaluates; the skill's runner then owns that cycle's local delivery and verification. Without `--advance`, process the existing snapshot only.

Next: [Notify](notify.md) when the caller requested processing, or return an observation-only summary.
