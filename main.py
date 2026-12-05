"""KitchenFlow capacity demonstration and local notification API."""
import asyncio
from contextvars import ContextVar
from datetime import date
import json
import os
from pathlib import Path
from time import monotonic
from typing import Literal, Optional
from uuid import uuid4
from threading import Thread
from experiments import execute
import calibration

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from restaurant import CUISINES, PROFILES, service_defaults
from workflow import Demo, PLATFORM_NAMES, make_plan, station_specs
from toast_data import DATA, CATALOG, forecast as toast_demand_for_date

HERE = Path(__file__).parent
app = FastAPI(title='KitchenFlow')
HOSTED = os.getenv('VERCEL') == '1'
if HOSTED:
    app.add_middleware(GZipMiddleware, compresslevel=3)
app.mount('/static', StaticFiles(directory=HERE/'app'/'static'), name='static')
Cuisine = Literal['American', 'Indian']


class PlanConfig(BaseModel):
    model_config = ConfigDict(extra='forbid')
    cuisine: Cuisine = 'Indian'
    seats: int = Field(50, ge=50, le=200)
    service_date: date = Field(date(2026, 12, 7), ge=date(3, 1, 1))
    daily_covers: int = Field(300, ge=0, le=900)
    pickup_orders: int = Field(40, ge=0, le=300)
    delivery_orders: int = Field(30, ge=0, le=300)

    @model_validator(mode='after')
    def apply_restaurant_profile(self):
        defaults = service_defaults(self.cuisine, self.service_date)
        for field, value in defaults.items():
            if field not in self.model_fields_set:
                setattr(self, field, value)
        low, high = PROFILES[self.cuisine]['seat_range']
        if not low <= self.seats <= high:
            raise ValueError(f'{self.cuisine} service requires {low} seats' if low == high
                             else f'{self.cuisine} service requires {low}–{high} seats')
        return self


class DemoConfig(PlanConfig):
    time_range: Optional[Literal['all_day', 'afternoon', 'dinner']] = None
    scenario: Literal['dinner_rush', 'expected'] = 'expected'
    intervention: Literal['monitor', 'busy', 'pause', 'auto'] = 'auto'
    busy_extra_minutes: Optional[int] = Field(None, ge=1, le=120)
    busy_duration_minutes: Optional[int] = Field(None, ge=5, le=240)
    cooks: Optional[int] = Field(None, ge=2, le=20)
    seed: int = Field(42, ge=0, le=2**32-1)
    calibration_id: Optional[str] = None

    @model_validator(mode='after')
    def indian_monitor_defaults(self):
        if self.cuisine == 'Indian' and self.cooks is not None and self.cooks > 8:
            raise ValueError('Indian research staffing supports at most 8 line cooks')
        if self.intervention == 'busy' and (self.busy_extra_minutes is None or self.busy_duration_minutes is None):
            raise ValueError('Busy Mode requires an added-time amount and duration selected for this service.')
        if self.cuisine == 'Indian':
            if 'scenario' not in self.model_fields_set:
                self.scenario = 'expected'
        return self



class Notification(BaseModel):
    model_config = ConfigDict(extra='forbid')
    session_id: str
    notification_id: str
    state: Literal['OVERLOADED', 'NORMAL']
    observed_at: str
    clearance_minutes: float
    open_tickets: int
    cooks: int
    resource_pressure_pct: float
    orders_by_origin: dict[str, int] = Field(default_factory=dict)
    orders_by_service: dict[str, int] = Field(default_factory=dict)


# One worker; separate sessions, two-hour expiry, bounded memory for local demonstrations.
sessions = {}
experiments = {}
playback_service: ContextVar[tuple[str, Demo] | None] = ContextVar('playback_service', default=None)


class ExperimentConfig(DemoConfig):
    runs: int = Field(100, ge=1, le=10000)


@app.post('/api/experiments')
async def start_experiment(config: ExperimentConfig):
    if config.service_date.weekday() in PROFILES[config.cuisine]['closed_weekdays']:
        raise HTTPException(422, 'Choose an open service date.')
    if any(j['status'] in ('running', 'starting') for j in experiments.values()):
        raise HTTPException(409, 'An experiment is already running. Wait or cancel it first.')
    # Keep only a bounded number of small summaries in memory.
    while len(experiments) >= 10:
        experiments.pop(next(iter(experiments)))
    job_id = str(uuid4())
    job = {'id': job_id, 'status': 'starting', 'requested_runs': config.runs,
           'completed': 0, 'summary': None, 'cancel': False, 'elapsed_seconds': 0,
           'basis': ('Selected prior-year baseline with varying arrivals, baskets and preparation times.' if config.cuisine == 'Indian'
                     else 'Planned weekday demand with varying arrivals and baskets; recipe timings are fixed scenario estimates.')
                    + ' Same kitchen and automatic control as the service run.',
           'config': {k: v for k, v in calibrated_config(config).items() if k != 'runs'}}
    experiments[job_id] = job
    Thread(target=execute, args=(job, job['config'], config.runs), daemon=True).start()
    return dict(job)


@app.get('/api/experiments/{job_id}')
def read_experiment(job_id: str):
    if job_id not in experiments:
        raise HTTPException(404, 'Experiment not found; summaries last for this server session.')
    return dict(experiments[job_id])


@app.post('/api/experiments/{job_id}/cancel')
def cancel_experiment(job_id: str):
    job = experiments.get(job_id)
    if job is None:
        raise HTTPException(404, 'Experiment not found.')
    job['cancel'] = True
    return dict(job)


calibration_jobs = {}


@app.post('/api/calibration')
def start_calibration(config: DemoConfig):
    if config.service_date.weekday() in PROFILES[config.cuisine]['closed_weekdays']:
        raise HTTPException(422, 'Choose an open service date.')
    values = config.model_dump(mode='json')
    key, _ = calibration.identity(values)
    cached = calibration.read(values)
    if cached:
        return dict(id=key, status='complete', completed=cached['trials'], total=cached['trials'], report=cached)
    job = calibration_jobs.get(key)
    if job and job['status'] != 'failed':
        return dict(job)
    if sum(j['status'] == 'running' for j in calibration_jobs.values()) >= 3:
        raise HTTPException(409, 'Capacity calibration is busy. Try again shortly.')
    from operating_policy import COMPARISON_SEEDS
    job = dict(id=key, status='running', completed=0, total=2*len(COMPARISON_SEEDS), report=None)
    calibration_jobs[key] = job
    def run():
        try:
            result = calibration.build(values, lambda n, total: job.update(completed=n, total=total))
            job.update(status='complete', report=result)
        except Exception as error:
            job.update(status='failed', error=str(error))
    Thread(target=run, daemon=True).start()
    return dict(job)


@app.get('/api/calibration/{key}')
def calibration_status(key: str):
    job = calibration_jobs.get(key)
    if job is None:
        raise HTTPException(404, 'Calibration not found. Start service again.')
    return dict(job)


def calibrated_config(config):
    values = config.model_dump(mode='json')
    if config.calibration_id:
        report = calibration.read(values)
        if report is None or report['id'] != config.calibration_id:
            raise HTTPException(409, 'Kitchen or demand inputs changed. Recalibrate before starting.')
        values['_calibration'] = report
    elif config.intervention == 'auto':
        report = calibration.read(values)
        if report:
            values['_calibration'] = report
    return values


def get_session(session_id):
    item = sessions.get(session_id)
    if item is None or monotonic()-item['created'] > 7200:
        sessions.pop(session_id, None)
        raise HTTPException(404, 'Service session expired. Start a new service.')
    return item


def receiver_demo(session_id):
    playback = playback_service.get()
    if playback is not None and playback[0] == session_id:
        return playback[1]
    return get_session(session_id)['demo']


@app.get('/menu', include_in_schema=False)
@app.get('/kitchen', include_in_schema=False)
@app.get('/traffic', include_in_schema=False)
@app.get('/simulation', include_in_schema=False)
@app.get('/')
def home():
    return FileResponse(HERE/'app'/'index.html', headers={'Cache-Control': 'no-cache'})


@app.get('/restaurant-assumptions.pdf')
def assumptions():
    return FileResponse(HERE/'app'/'static'/'restaurant-assumptions.pdf', media_type='application/pdf')


@app.get('/documentation', include_in_schema=False)
def documentation():
    return FileResponse(HERE/'app'/'documentation.html', media_type='text/html')


@app.get('/icon.png')
def icon():
    return FileResponse(HERE/'app'/'static'/'icon.png')


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.get('/api/config')
def configuration():
    profiles = {}
    for cuisine in CUISINES:
        profiles[cuisine] = {**PROFILES[cuisine], 'stations': station_specs(cuisine)}
        if cuisine == 'American':
            from american import CATALOG as AMERICAN_CATALOG
            profiles[cuisine]['recipes'] = AMERICAN_CATALOG
        if cuisine == 'Indian':
            profiles[cuisine]['recipes'] = CATALOG
            profiles[cuisine]['hourly_shares'] = toast_demand_for_date('2026-12-07')['hourly_shares']
            profiles[cuisine]['toast'] = {k: DATA[k] for k in ('period', 'nonvoid_orders', 'observed_dates', 'channels', 'classifications')}
    return {'cuisines': CUISINES, 'profiles': profiles, 'platforms': list(PLATFORM_NAMES), 'stream_playback': HOSTED}


@app.post('/api/plan')
def plan(config: PlanConfig):
    return make_plan(**config.model_dump(mode='json'))


async def new_demo(config: DemoConfig):
    if config.service_date.weekday() in PROFILES[config.cuisine]['closed_weekdays']:
        raise HTTPException(422, 'Indian service is closed on Tuesdays. Choose another service date.')
    # CPU simulation runs in a thread so other demo sessions can still receive notifications.
    values = calibrated_config(config)
    # Apply the same policy from opening, including work carried into later views.
    if config.intervention == 'auto':
        values['time_range'] = 'all_day'
    demo = await asyncio.to_thread(Demo, values)
    demo.config['time_range'] = config.time_range
    demo.external_platform_control = True
    return demo


async def prepare_demo(session_id, demo, config: DemoConfig):
    start_hour = {'afternoon': 14, 'dinner': 17}.get(config.time_range)
    if config.intervention == 'auto' and config.time_range is None and config.cuisine == 'Indian':
        start_hour = 17
    if start_hour is not None:
        while demo.minute < start_hour * 60 and not demo.complete:
            await run_step(session_id, demo)
    # Playback counters describe the selected viewing window; carried work/history remain intact.
    demo.step_number = 0
    demo.total_steps = max(0, (demo.close_minute-demo.minute)//5)


@app.post('/api/demo')
async def start_demo(config: DemoConfig):
    demo = await new_demo(config)
    now = monotonic()
    for key, item in list(sessions.items()):
        if now-item['created'] > 7200:
            del sessions[key]
    if len(sessions) >= 50:
        del sessions[next(iter(sessions))]
    session_id = str(uuid4())
    sessions[session_id] = {'created': now, 'demo': demo, 'lock': asyncio.Lock()}
    await prepare_demo(session_id, demo, config)
    return {'session_id': session_id, **demo.snapshot()}


@app.post('/api/playback')
async def stream_playback(config: DemoConfig):
    demo = await new_demo(config)
    session_id = str(uuid4())

    async def frames():
        # Internal ASGI receivers share this request's service without a process-wide session.
        token = playback_service.set((session_id, demo))
        try:
            await prepare_demo(session_id, demo, config)
            final_retry = False
            while True:
                snapshot = demo.snapshot()
                yield json.dumps(snapshot, separators=(',', ':')) + '\n'
                if snapshot['complete']:
                    if final_retry or not (snapshot['pending_controls'] or snapshot['pending_notifications']):
                        break
                    final_retry = True
                await run_step(session_id, demo)
        finally:
            playback_service.reset(token)

    return StreamingResponse(frames(), media_type='application/x-ndjson', headers={'Cache-Control': 'no-store'})


@app.get('/api/demo/{session_id}')
async def read_demo(session_id: str):
    session = get_session(session_id)
    async with session['lock']:
        return session['demo'].snapshot()


@app.post('/api/mock/platforms/{platform}/notifications')
async def receive_notification(platform: str, message: Notification,
                               actor: Optional[str] = Header(None, alias="X-KitchenFlow-Actor")):
    """Mock receiver, reached by an actual local HTTP/ASGI request from the agent."""
    demo = receiver_demo(message.session_id)
    if platform not in PLATFORM_NAMES:
        raise HTTPException(404, 'Unknown mock platform')
    payload = message.model_dump(exclude={'session_id'})
    matching = next((n for n in demo.pending if n['payload'] == payload), None)
    if matching is None:
        raise HTTPException(409, 'Notification does not match a pending agent observation')
    for notification in demo.pending:
        if notification is matching:
            break
        if platform in notification['remaining']:
            raise HTTPException(409, 'An earlier notification is still pending')
    receiver = demo.platforms[platform]
    newly_received = message.notification_id not in receiver['notification_ids']
    if newly_received:
        receiver['notification_ids'].append(message.notification_id)
        receiver['last_notification'] = message.state
        receiver['received_at'] = message.observed_at
        if demo.config.get('intervention') != 'auto':
            receiver['busy_until'] = (demo.minute + demo.config['busy_duration_minutes']
                                  if message.state == 'OVERLOADED' and demo.config.get('intervention') == 'busy' else
                                  None)
        if demo.config.get('intervention') != 'auto':
            receiver['extra_minutes'] = demo.config.get('busy_extra_minutes')
    for notification in demo.pending:
        if notification['payload'] == payload and platform in notification['remaining']:
            notification['remaining'].remove(platform)
    if newly_received and actor == 'skill':
        demo.note('API', f'Skill → {platform}', 'The external skill runner called this local mock receiver.',
                  {'method': 'POST', 'body': payload, 'actor': 'skill'})
        demo.note('ACK', f'{platform} acknowledged', f'Mock receiver confirmed {message.state}.',
                  {'notification_id': message.notification_id, 'mode': 'local_mock', 'actor': 'skill'})
    return {'acknowledged': True, 'platform': platform, 'notification_id': message.notification_id,
            'state': message.state, 'mode': 'local_mock', 'intervention': None}


async def dispatch_notifications(session_id, demo):
    # Dispatch HTTP requests through the same local ASGI app. No external vendor call or credentials.
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://kitchenflow.local') as client:
        for platform in PLATFORM_NAMES:
            for notification in demo.pending:
                if platform not in notification['remaining']:
                    continue
                path = f'/api/mock/platforms/{platform}/notifications'
                payload = {'session_id': session_id, **notification['payload']}
                demo.note('API', f'POST → {platform}', 'Sending the observed kitchen state to the local mock API.',
                          {'method': 'POST', 'path': path, 'body': payload})
                try:
                    response = await client.post(path, json=payload)
                    response.raise_for_status()
                    receipt = response.json()
                    if (receipt.get('acknowledged') is not True or
                            receipt.get('notification_id') != payload['notification_id'] or
                            receipt.get('platform') != platform or receipt.get('state') != payload['state'] or
                            payload['notification_id'] not in demo.platforms[platform]['notification_ids']):
                        raise ValueError('Receiver did not acknowledge this notification')
                    if platform in notification['remaining']:
                        notification['remaining'].remove(platform)
                    demo.note('ACK', f'{platform} acknowledged',
                              f'Mock receiver confirmed {receipt["state"]}.', receipt)
                except (httpx.HTTPError, ValueError) as error:
                    demo.note('RETRY', f'{platform} not confirmed',
                              f'Will retry on the next check. {error}')
                    # Preserve ordering: a pending overload must arrive before its recovery.
                    break


class PlatformCommand(BaseModel):
    model_config = ConfigDict(extra='forbid')
    session_id: str
    command_id: str
    state: Literal['Accepting Orders', 'Busy Mode', 'Paused', 'Closed']
    extra_minutes: int = Field(ge=0)
    issued_at: str


@app.post('/api/mock/platforms/{platform}/status')
async def set_platform_status(platform: str, message: PlatformCommand):
    demo = receiver_demo(message.session_id)
    if platform not in PLATFORM_NAMES:
        raise HTTPException(404, 'Unknown platform')
    payload = message.model_dump(exclude={'session_id'})
    matching = next((c for c in demo.pending_controls if c['payload'] == payload), None)
    if matching is None:
        raise HTTPException(409, 'Command does not match an agent decision')
    for command in demo.pending_controls:
        if command is matching:
            break
        if platform in command['remaining']:
            raise HTTPException(409, 'An earlier update is still pending')
    demo.apply_platform_control(platform, payload)
    return {'command_id': message.command_id, 'platform': platform,
            'state': demo.platform_statuses()[platform]['state']}


async def dispatch_controls(session_id, demo):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://kitchenflow.local') as client:
        for provider in PLATFORM_NAMES:
            for command in demo.pending_controls:
                if provider not in command['remaining']:
                    continue
                try:
                    response = await client.post(f'/api/mock/platforms/{provider}/status',
                                                 json={'session_id': session_id, **command['payload']})
                    response.raise_for_status()
                    result = response.json()
                    if (result.get('command_id') != command['payload']['command_id'] or
                            command['payload']['command_id'] not in demo.platforms[provider]['command_ids']):
                        raise ValueError('App state was not updated')
                except (httpx.HTTPError, ValueError) as error:
                    demo.note('RETRY', provider+' update pending', str(error))
                    break


async def run_step(session_id, demo, deliver_notifications=True):
    if not demo.complete:
        await asyncio.to_thread(demo.step, snapshot=False)
    if deliver_notifications:
        await dispatch_notifications(session_id, demo)
        await dispatch_controls(session_id, demo)


@app.post('/api/demo/{session_id}/step')
async def step_demo(session_id: str, deliver_notifications: bool = True):
    session = get_session(session_id)
    async with session['lock']:
        demo = session['demo']
        await run_step(session_id, demo, deliver_notifications)
        return demo.snapshot()


@app.get('/api/demo/{session_id}/platforms')
async def read_platforms(session_id: str):
    session = get_session(session_id)
    async with session['lock']:
        return {'mode': 'local_mock', 'platforms': session['demo'].snapshot()['platforms']}
