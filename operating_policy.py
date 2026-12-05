"""Paired evidence for scheduler-based admission versus a pressure-only reference."""
from statistics import mean

BASELINE = dict(overload_pct=100, recovery_pct=100, checks=2, pause_pct=100, pause_checks=2)


def baseline_policy(cuisine):
    return dict(BASELINE, pause_pct=250 if cuisine == 'American' else 100)


def reference_policy(config):
    # Reference pressure settings only; both policies use current kitchen inputs.
    policy = baseline_policy(config['cuisine'])
    if config['cuisine'] == 'Indian' and config['service_date'] == '2026-12-07':
        policy.update(pause_pct=250, pause_checks=1)
    return policy


def run(config, policy, seed, legacy=False):
    from workflow import Demo
    model = Demo(dict(config, intervention='auto', seed=seed, time_range='all_day', _fast=True,
                      _legacy_admission=legacy, _calibration={'status':'comparison','policy':policy}))
    for _ in range(432):
        model.step()
        if model.complete:
            break
    durations=sorted(model.completed_durations)
    return dict(seed=seed, service_completed=model.served_tickets-sum(model.recovery_counts.values()),
                cancel_comp_required=sum(model.recovery_counts.values()), completed=model.served_tickets,
                accepted=model.online_demand['accepted'], refused=model.online_demand['unavailable'],
                attempted=model.online_demand['attempted'], schedule_declined=model.online_demand['schedule_declined'],
                provider_unavailable=model.online_demand['provider_unavailable'], closed=model.online_demand['closed'],
                direct_pickup_refused=model.online_demand['direct_pickup_refused'], unseated_guests=model.unseated,
                p90=durations[int((len(durations)-1)*.9)] if durations else 0,
                maximum=max(durations,default=0), mean=mean(durations) if durations else 0,
                overrun=max(0,model.minute-model.close_minute), complete=model.complete,
                offered=dict(model.offered_menu_counts))


def summarize(rows):
    return {key:round(mean(row[key] for row in rows),2) for key in
            ('service_completed','cancel_comp_required','completed','accepted','refused','attempted',
             'schedule_declined','provider_unavailable','closed','direct_pickup_refused','unseated_guests',
             'p90','maximum','mean','overrun')}


def build(config, progress=lambda *args: None):
    from calibration import read, identity, CACHE, LOCK
    import json
    cached=read(config)
    if cached:
        return cached
    with LOCK:
        cached=read(config)
        if cached:
            return cached
        key,basis=identity(config)
        current,previous=[],[]
        seeds=(40,41,42)
        for index,seed in enumerate(seeds):
            previous.append(run(config,reference_policy(config),seed,legacy=True))
            progress(index*2+1,len(seeds)*2)
            current.append(run(config,baseline_policy(config['cuisine']),seed))
            progress(index*2+2,len(seeds)*2)
            assert previous[-1]['attempted']==current[-1]['attempted']
            assert previous[-1]['offered']==current[-1]['offered']
        if identity(config)[0]!=key:
            raise RuntimeError('Model changed during comparison; rerun against the current model')
        report=dict(id=key,basis=basis,kind='operating_policy_search',status='scheduler_admission',
                    policy=baseline_policy(config['cuisine']),validation=summarize(current),
                    baseline_validation=summarize(previous),validation_samples=current,baseline_samples=previous,
                    trials=len(seeds)*2,training_runs=0,validation_runs=len(seeds)*2,
                    explanation='Each incoming basket is forecast against accepted commitments. Apps pause only when no distinct single-item menu route fits; every actual basket is checked separately.',
                    evidence_limits='Paired comparison, not policy tuning or mathematical optimality. Future arrivals, forecast error and dining-room losses remain limitations.')
        CACHE.mkdir(parents=True,exist_ok=True)
        temporary=CACHE/(key+'.tmp')
        temporary.write_text(json.dumps(report,indent=2)+'\n')
        temporary.replace(CACHE/(key+'.json'))
        return report
