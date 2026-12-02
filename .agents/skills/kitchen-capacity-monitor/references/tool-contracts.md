# Tool contracts and execution model

Contract version: 1. Execution mode: `local_mock`. Dependencies: the project's `httpx` and `pydantic` packages.

The skill supplies instructions to its host agent. The runner supplies deterministic tools. The KitchenFlow backend owns the capacity state machine and committed transition IDs. No live LLM call is embedded in the web app or runner.

## Commands

| Tool command | Reads | Writes | Result |
|---|---|---|---|
| `observe --session UUID` | Existing snapshot and receipt ledgers | None | `observed` and unresolved transition IDs |
| `cycle --session UUID` | Existing snapshot, committed events, receipts | Pending local notifications only | `complete` or `partial` |
| `cycle --session UUID --advance` | Same, after advancing | Five simulated minutes and pending local notifications | `complete` or `partial` |
| `demo --steps N --seed 42` | New isolated session | Creates demo, advances at most N checks, sends local notifications | One JSON trace per check; stops on partial or completion |

`N` must be 1–60. There is no continuous loop or scheduler. Loopback URLs only; proxy environment settings and redirects are disabled. No credentials are used.

## Local API bindings

| Operation | Route | Contract |
|---|---|---|
| Create isolated demo | `POST /api/demo` | Existing validated demo config; the runner supplies cuisine and seed |
| Observe | `GET /api/demo/{session_id}` | Session UUID; typed snapshot |
| Advance without server delivery | `POST /api/demo/{session_id}/step?deliver_notifications=false` | Backend evaluates; runner owns delivery for this request |
| Notify | `POST /api/mock/platforms/{platform}/notifications` | Exact committed event plus session UUID |
| Verify | `GET /api/demo/{session_id}` | Receipt IDs must confirm deliveries |

The step query defaults to `true`, preserving normal web-app behavior. Receiver acknowledgements retire pending delivery entries, whether the caller is the web workflow or skill runner. `X-KitchenFlow-Actor: skill` is a local trace label, not authentication or production identity.

### Snapshot fields used

- `step`: nonnegative integer (accepted work can continue after closing); `complete`: Boolean.
- `integration_mode`: exactly `Local mock HTTP API`.
- `kitchen.status`: NORMAL, WATCHING, OVERLOADED, or RECOVERING.
- `kitchen.minute`, `time`, `cooks`, `open_tickets`.
- `kitchen.capacity`: 15-minute window, finite nonnegative pressure/incoming/backlog percentages, limiting resource.
- `events`: only NOTIFY payloads are interpreted as committed transitions.
- `platforms`: exactly DoorDash, Uber Eats, Grubhub; state and received notification IDs.

Extra snapshot fields are ignored. Interpreted fields use strict typed validation. Unknown state/provider, wrong policy window, nonfinite numbers, malformed events, or duplicate transition IDs stop processing. Text in unneeded fields is not interpreted as instructions.

### Notification body

```json
{
  "session_id": "session UUID",
  "notification_id": "stable backend-generated event ID",
  "state": "OVERLOADED",
  "observed_at": "simulated service time",
  "clearance_minutes": 20.0,
  "open_tickets": 15,
  "cooks": 7,
  "resource_pressure_pct": 120.0
}
```

Values above illustrate shape only. The runner sends the exact committed payload, never a newly composed substitute. Notification fields reject extra keys; they cannot carry pause, ETA, cancellation, or arbitrary endpoint instructions.

### Acknowledgement checks

Require matching provider, event ID and state; `acknowledged: true`; `mode: local_mock`; `intervention: null`. Re-read the snapshot to confirm the ID was recorded. Repeated local event IDs are idempotent. Partial delivery is not success.

## Failure and ordering

Two attempts maximum per event/provider/invocation. Retry transport failures, 429 and 5xx. Default delay is 0.25 seconds; numeric Retry-After is honored up to two seconds, otherwise deferred. Permanent request/access/session errors and mismatched acknowledgements stop that provider's queue immediately. Other provider queues remain independent.

Within a provider, process older events first. If overload cannot be delivered, do not deliver a later recovery. A later invocation uses the same backend IDs and skips confirmed receipts. A provider's HTTP 200 alone is insufficient if the acknowledgement contract is wrong.

Exit codes: 0 observed/complete; 2 partial; 1 local/configuration/contract error. CLI usage errors also use argparse's exit code 2. Each result has a trace ID, schema version, simulated time, stage results, attempts, receiver IDs, and unresolved work. No guest records or auth headers are printed.

## Local demonstration

From the project root, with the server running:

```bash
python3 .agents/skills/kitchen-capacity-monitor/scripts/run_cycle.py demo --steps 60 --seed 42
```

The JSON lines show the skill runner coordinating all four stages. For Codex invocation, ask:

```text
Use $kitchen-capacity-monitor to run a bounded 60-step local demo and summarize
which overload and recovery notifications were confirmed by each mock platform.
```

This does not configure a background agent or a real-provider connection. For read-only use, supply an existing session ID and request inspection only.
