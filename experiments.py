"""Bounded Monte Carlo jobs using the same kitchen scheduler as service playback."""
from collections import Counter
from statistics import mean
from time import monotonic

from toast_data import forecast
from workflow import Demo


def percentile(values, q):
    if not values:
        return None
    values = sorted(values)
    return round(values[min(len(values)-1, int((len(values)-1)*q))], 1)


def run_trial(config, seed, cancel=lambda: False):
    config = dict(config, seed=seed, time_range='all_day', _fast=True)
    if config.get('intervention') == 'auto' and '_calibration' not in config:
        from calibration import read
        config['_calibration'] = read(config)
    sampled_date = None
    if config['cuisine'] == 'Indian':
        sampled_date = forecast(config['service_date'])['basis']['baseline_date']
        # Preserve baseline targets (and explicit overrides); arrivals, baskets and
        # preparation times vary by seed rather than substituting other seasons.
    model = Demo(config)
    limiting = Counter()
    overloaded_minutes = 0
    overloaded = False
    open_at_close = 0
    # At most 36 additional hours, including service: incomplete trials are reported.
    for _ in range(432):
        if cancel():
            return None
        state = model.step()
        if model.overloaded:
            overloaded = True
            overloaded_minutes += 5
            limiting[state['kitchen']['capacity']['bottleneck']] += 1
        if model.minute == model.close_minute:
            open_at_close = state['kitchen']['open_tickets']
        if state['complete']:
            break
    return {'seed': seed, 'historical_date_sampled': sampled_date,
            'overloaded': overloaded, 'overload_minutes': overloaded_minutes,
            'mean_ready_minutes': round(mean(model.completed_durations), 1) if model.completed_durations else 0,
            'p90_ready_minutes': percentile(model.completed_durations, .9),
            'max_ready_minutes': max(model.completed_durations, default=0),
            'open_at_close': open_at_close, 'open_at_intake_cutoff': model.open_at_intake_cutoff,
            'window': 'Full service from opening through kitchen clearance', 'complete': model.complete,
            'clear_after_close_minutes': max(0, model.minute-model.close_minute) if model.complete else None,
            'limiting_resource': limiting.most_common(1)[0][0] if limiting else None,
            'accepted': model.served_tickets+sum(t['ready'] is None for t in model.tickets),
            'unavailable': model.online_demand['unavailable'],
            'cancel_comp_required': sum(model.recovery_counts.values()),
            'completed_before_cancel_comp_limit': sum(model.completed_before_limit.values()),
            'service_metrics': model.service_metrics(),
            'unseated_guests': model.unseated, 'walkouts': None,
            'direct_pickup_refused': model.online_demand['direct_pickup_refused']}


def summarize(results):
    return {'completed_runs': len(results),
            'overload_probability_pct': round(100*mean(r['overloaded'] for r in results), 1),
            'mean_overload_minutes': round(mean(r['overload_minutes'] for r in results), 1),
            'median_run_mean_ready_minutes': percentile([r['mean_ready_minutes'] for r in results], .5),
            'median_run_p90_ready_minutes': percentile([r['p90_ready_minutes'] for r in results if r['p90_ready_minutes'] is not None], .5),
            'mean_unseated_guests': round(mean(r['unseated_guests'] for r in results), 1),
            'mean_walkouts': None,
            'mean_direct_pickup_refused': round(mean(r['direct_pickup_refused'] for r in results), 1),
            'mean_online_unavailable': round(mean(r['unavailable'] for r in results), 1),
            'max_ready_minutes': max(r['max_ready_minutes'] for r in results),
            'mean_open_at_close': round(mean(r['open_at_close'] for r in results), 1),
            'incomplete_runs': sum(not r['complete'] for r in results),
            'bottlenecks': dict(Counter(r['limiting_resource'] for r in results if r['limiting_resource'])),
            'service_metrics': [dict(channel=row['channel'],
                                     completed=sum(r['service_metrics'][i]['completed'] for r in results),
                                     cancel_comp_required=sum(r['service_metrics'][i]['cancel_comp_required'] for r in results),
                                     open_over_limit=sum(r['service_metrics'][i]['open_over_limit'] for r in results))
                                for i, row in enumerate(results[0].get('service_metrics', []))],
            'sample': results[0]}


def execute(job, config, runs):
    results = []
    started = monotonic()
    job.update(status='running')
    try:
        for i in range(runs):
            result = run_trial(config, (config['seed']+i) % (2**32), lambda: job['cancel'])
            if result is None:
                break
            results.append(result)
            job.update(summary=summarize(results), completed=len(results), elapsed_seconds=round(monotonic()-started, 1))
        job.update(status='cancelled' if job['cancel'] else 'complete')
    except Exception as error:
        job.update(status='failed', error=str(error))
