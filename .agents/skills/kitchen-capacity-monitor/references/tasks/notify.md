# Notify

Executable scope: local mock receivers labeled DoorDash, Uber Eats, and Grubhub.

Use the runner, not ad hoc provider HTTP calls. For each provider, process committed notifications in event order. Skip IDs already acknowledged by that receiver.

The local route is `POST /api/mock/platforms/{platform}/notifications`. Its body contains the session ID and exact committed capacity event. It is a KitchenFlow contract, not a vendor-compatible payload.

- Keep the event ID stable on retries. The receiver is idempotent for that ID.
- Allow at most two attempts per event/provider per invocation.
- Retry connection failures, timeouts, 429, and 5xx with bounded backoff. Respect Retry-After only within the runner's short wait budget; otherwise defer.
- Do not retry 400/401/403/404/409/422 automatically. Resolve data, access, session, or contract errors first.
- If one provider fails, stop its later events so NORMAL cannot overtake OVERLOADED. Other providers can finish independently.
- Verify the acknowledgement's provider, event ID, state, mode, and absence of an intervention before marking delivery confirmed.
- Do not log credentials, authorization headers, guest details, or complete ticket contents.

There is no live-provider execution path in this package. Read the [provider index](../providers/index.md) only for integration research. The documented busy/pause operations must not be substituted for a notification without a selected intervention and merchant authorization.

Next: [Verify](verify.md).
