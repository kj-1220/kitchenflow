"""Bounded KitchenFlow skill tools. Only local mock notifications can be sent."""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from typing import Literal, Optional
from urllib.parse import quote, urlsplit
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

PROVIDERS = ('DoorDash', 'Uber Eats', 'Grubhub')
MAX_ATTEMPTS = 2


class Contract(BaseModel):
    model_config = ConfigDict(strict=True)


class CreatedSession(Contract):
    session_id: str


class Capacity(Contract):
    window_minutes: Literal[15]
    pressure_pct: float = Field(ge=0, allow_inf_nan=False)
    incoming_pct: float = Field(ge=0, allow_inf_nan=False)
    backlog_pct: float = Field(ge=0, allow_inf_nan=False)
    bottleneck: str


class Kitchen(Contract):
    status: Literal['NORMAL', 'WATCHING', 'OVERLOADED', 'RECOVERING']
    minute: int = Field(ge=660)
    time: str
    cooks: int = Field(ge=2)
    open_tickets: int = Field(ge=0)
    capacity: Capacity


class Notification(Contract):
    model_config = ConfigDict(extra='forbid')
    notification_id: str = Field(min_length=1, max_length=128)
    state: Literal['OVERLOADED', 'NORMAL']
    observed_at: str
    clearance_minutes: float = Field(ge=0, allow_inf_nan=False)
    open_tickets: int = Field(ge=0)
    cooks: int = Field(ge=2)
    resource_pressure_pct: float = Field(ge=0, allow_inf_nan=False)
    orders_by_origin: dict[str, int] = Field(default_factory=dict)
    orders_by_service: dict[str, int] = Field(default_factory=dict)


class Event(Contract):
    kind: str
    details: Optional[dict] = None


class Receiver(Contract):
    last_notification: Optional[Literal['OVERLOADED', 'NORMAL']] = None
    notification_ids: list[str]


class Snapshot(Contract):
    step: int = Field(ge=0)
    complete: bool
    kitchen: Kitchen
    platforms: dict[str, Receiver]
    events: list[Event]
    integration_mode: Literal['Local mock HTTP API']

    @field_validator('platforms')
    @classmethod
    def known_receivers(cls, value):
        if set(value) != set(PROVIDERS):
            raise ValueError('Expected exactly the three supported local mock providers')
        return value


class Receipt(Contract):
    acknowledged: Literal[True]
    platform: Literal['DoorDash', 'Uber Eats', 'Grubhub']
    notification_id: str
    state: Literal['OVERLOADED', 'NORMAL']
    mode: Literal['local_mock']
    intervention: None


def local_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1')
            or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
        raise ValueError('Only an HTTP loopback origin is supported; live provider execution is disabled')
    _ = parsed.port  # validate the port
    return value.rstrip('/')


def session_uuid(value):
    return str(UUID(value))


def request(client, method, path, payload=None, skill=False):
    response = client.request(method, path, json=payload,
                              headers={'X-KitchenFlow-Actor': 'skill'} if skill else {})
    if response.is_redirect:
        raise ValueError('Redirect refused by the local-only tool contract')
    response.raise_for_status()
    return response.json()


def observe(client, session_id):
    return Snapshot.model_validate(request(client, 'GET', f'/api/demo/{session_uuid(session_id)}'))


def evaluate(snapshot):
    events = []
    seen = set()
    for event in snapshot.events:
        if event.kind != 'NOTIFY':
            continue
        notification = Notification.model_validate(event.details)
        if notification.notification_id in seen:
            raise ValueError('Duplicate committed transition ID in snapshot')
        seen.add(notification.notification_id)
        events.append(notification)
    return events


def wait_seconds(response, attempt):
    header = response.headers.get('Retry-After') if response is not None else None
    if header is not None:
        try:
            delay = float(header)
        except ValueError:
            return None  # HTTP-date Retry-After is deferred, not guessed.
        return delay if math.isfinite(delay) and 0 <= delay <= 2 else None
    return .25 * attempt


def send_one(client, session_id, provider, notification, attempts):
    path = f'/api/mock/platforms/{quote(provider, safe="")}/notifications'
    payload = {'session_id': session_id, **notification.model_dump()}
    for attempt in range(1, MAX_ATTEMPTS+1):
        record = {'provider': provider, 'notification_id': notification.notification_id,
                  'state': notification.state, 'attempt': attempt}
        retry = False
        response = None
        try:
            result = request(client, 'POST', path, payload, skill=True)
            receipt = Receipt.model_validate(result)
            if (receipt.platform != provider or receipt.notification_id != notification.notification_id
                    or receipt.state != notification.state):
                raise ValueError('Acknowledgement does not match the pending event')
            record['outcome'] = 'acknowledged'
            attempts.append(record)
            return True
        except httpx.HTTPStatusError as error:
            response = error.response
            record.update(outcome='http_error', status_code=response.status_code)
            retry = response.status_code == 429 or response.status_code >= 500
        except httpx.RequestError:
            record['outcome'] = 'transport_error'
            retry = True
        except (ValueError, ValidationError):
            record['outcome'] = 'invalid_acknowledgement'
        attempts.append(record)
        delay = wait_seconds(response, attempt)
        if not retry or attempt == MAX_ATTEMPTS or delay is None:
            return False
        time.sleep(delay)
    return False


def summarize(snapshot, session_id, stages, attempts, outcome):
    events = evaluate(snapshot)
    unresolved = [{'provider': provider, 'notification_id': n.notification_id, 'state': n.state}
                  for provider in PROVIDERS for n in events
                  if n.notification_id not in snapshot.platforms[provider].notification_ids]
    return {'schema_version': 1, 'trace_id': str(uuid4()), 'mode': 'local_mock', 'session_id': session_id,
            'outcome': outcome, 'step': snapshot.step, 'complete': snapshot.complete,
            'observed_time': snapshot.kitchen.time, 'kitchen_state': snapshot.kitchen.status,
            'bottleneck': snapshot.kitchen.capacity.bottleneck,
            'resource_pressure_pct': snapshot.kitchen.capacity.pressure_pct,
            'stages': stages, 'attempts': attempts, 'unresolved': unresolved,
            'receivers': {p: {'state': r.last_notification, 'receipt_ids': r.notification_ids}
                          for p, r in snapshot.platforms.items()}}


def inspect(client, session_id):
    session_id = session_uuid(session_id)
    snapshot = observe(client, session_id)
    evaluate(snapshot)  # validate committed payloads even in read-only mode
    return summarize(snapshot, session_id, [{'task': 'observe', 'outcome': 'validated'},
                                          {'task': 'evaluate', 'outcome': 'backend_state_read'}], [], 'observed')


def cycle(client, session_id, advance=False):
    session_id = session_uuid(session_id)
    snapshot = observe(client, session_id)
    stages = [{'task': 'observe', 'outcome': 'validated'}]
    evaluate(snapshot)
    if advance and not snapshot.complete:
        snapshot = Snapshot.model_validate(request(client, 'POST', f'/api/demo/{session_id}/step?deliver_notifications=false', {}))
    notifications = evaluate(snapshot)
    stages.append({'task': 'evaluate', 'outcome': 'backend_state_read', 'transition_count': len(notifications)})
    attempts = []
    for provider in PROVIDERS:
        acknowledged = set(snapshot.platforms[provider].notification_ids)
        for notification in notifications:
            if notification.notification_id in acknowledged:
                continue
            if not send_one(client, session_id, provider, notification, attempts):
                break  # no later recovery can overtake this provider's failed overload
            acknowledged.add(notification.notification_id)
    stages.append({'task': 'notify', 'outcome': 'local_requests_processed'})
    verified = observe(client, session_id)
    result = summarize(verified, session_id, stages, attempts, 'complete')
    result['outcome'] = 'partial' if result['unresolved'] else 'complete'
    stages.append({'task': 'verify', 'outcome': result['outcome']})
    return result


def positive_steps(value):
    steps = int(value)
    if not 1 <= steps <= 60:
        raise argparse.ArgumentTypeError('Choose 1–60 steps')
    return steps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('observe', 'cycle'):
        command = commands.add_parser(name)
        command.add_argument('--session', required=True)
        if name == 'cycle':
            command.add_argument('--advance', action='store_true')
    demo = commands.add_parser('demo')
    demo.add_argument('--steps', type=positive_steps, default=1)
    demo.add_argument('--seed', type=int, default=42)
    demo.add_argument('--cuisine', choices=('American', 'Indian'), default='Indian')
    args = parser.parse_args()
    try:
        base = local_url(args.base_url)
        with httpx.Client(base_url=base, timeout=10, follow_redirects=False, trust_env=False) as client:
            if args.command == 'observe':
                result = inspect(client, args.session)
            elif args.command == 'cycle':
                result = cycle(client, args.session, args.advance)
            else:
                created = CreatedSession.model_validate(request(client, 'POST', '/api/demo', {'cuisine': args.cuisine, 'seed': args.seed, 'intervention': 'monitor'}))
                session_id = session_uuid(created.session_id)
                for _ in range(args.steps):
                    result = cycle(client, session_id, advance=True)
                    print(json.dumps(result))
                    if result['outcome'] != 'complete' or result['complete']:
                        break
                return 2 if result['outcome'] == 'partial' else 0
        print(json.dumps(result))
        return 2 if result['outcome'] == 'partial' else 0
    except (ValueError, ValidationError, httpx.HTTPError) as error:
        # Do not echo arbitrary response bodies, payloads, URLs or credentials.
        category = 'invalid_contract' if isinstance(error, ValidationError) else (
            'http_error' if isinstance(error, httpx.HTTPStatusError) else (
            'transport_error' if isinstance(error, httpx.RequestError) else 'configuration_or_contract_error'))
        detail = {'schema_version': 1, 'trace_id': str(uuid4()), 'outcome': 'error', 'mode': 'local_mock',
                  'category': category, 'message': 'Local tool failed; check session, configuration and server. No live-provider fallback.'}
        if isinstance(error, httpx.HTTPStatusError):
            detail['status_code'] = error.response.status_code
        print(json.dumps(detail))
        return 1


if __name__ == '__main__':
    sys.exit(main())
