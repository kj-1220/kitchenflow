"""Anonymous Toast evidence, demand distributions and auditable recipe estimates."""
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache
import json
from pathlib import Path

DATA = json.loads((Path(__file__).parent/'app/data/toast_profile.json').read_text())
CHANNEL_KEYS = {'Dine-in': 'diners', 'Pickup': 'pickup', 'Delivery': 'delivery', 'Unknown': 'unknown'}
CURRY_TIKKA = 'Batch-cooked chicken for curry'
CURRY_TIKKA_DISHES = frozenset(('Chicken Tikka Masala', 'Butter Chicken', 'Chicken Makhani'))


@lru_cache(maxsize=7)
def demand(weekday):
    """Same-weekday observed dates; Tuesday retained for audit but closed by restaurant policy."""
    days = [(d, r) for d, r in DATA['days'].items() if r['weekday'] == weekday]
    return aggregate(days)


def aggregate(days):
    totals = Counter()
    bins = Counter()
    guests = 0
    party_sizes = Counter()
    for _, row in days:
        guests += row['guests']
        party_sizes.update({int(k): v for k, v in row.get('party_sizes', {}).items()})
        totals.update(row['counts'])
        for b in row['bins']:
            bins[(min(20, max(10, b['hour'])), b['channel'], b['origin'], b['classification'])] += b['count']
    count = max(1, len(days))
    by_channel = {}
    for channel in CHANNEL_KEYS:
        denom = totals[channel] or 1
        by_channel[channel] = [sum(n for (hour, ch, _, _), n in bins.items() if ch == channel and hour == h)/denom
                               for h in range(10, 21)]
        if not any(by_channel[channel]):
            by_channel[channel] = [1/11]*11
    total = sum(totals.values()) or 1
    shares = [sum(n for (hour, _, _, _), n in bins.items() if hour == h)/total for h in range(10, 21)]
    party_mean = guests/max(1, totals['Dine-in'])
    return {'diners': round(guests/count), 'pickup': round(totals['Pickup']/count),
            'delivery': round(totals['Delivery']/count), 'unknown': totals['Unknown']/count,
            'party_mean': party_mean or 4, 'hourly_shares': shares, 'channel_shares': by_channel,
            'party_sizes': dict(party_sizes) or {4: 1},
            'bins': [{'hour': h, 'channel': c, 'origin': o, 'classification': f, 'count': n}
                     for (h, c, o, f), n in sorted(bins.items())],
            'history': [{'date': d, 'diners': r['guests'], 'pickup': r['counts'].get('Pickup', 0),
                         'delivery': r['counts'].get('Delivery', 0), 'unknown': r['counts'].get('Unknown', 0)}
                        for d, r in days],
            'mean_sales': sum(r['amount'] for _, r in days)/count}


@lru_cache(maxsize=256)
def forecast(service_date):
    """Prior-year same ordinal weekday in month; disclose any missing-date fallback."""
    target = date.fromisoformat(str(service_date))
    first = date(target.year-1, target.month, 1)
    ordinal = (target.day-1)//7
    expected = first + timedelta(days=(target.weekday()-first.weekday())%7 + 7*ordinal)
    same_month = [(d, r) for d, r in sorted(DATA['days'].items())
                  if date.fromisoformat(d).year == target.year-1
                  and date.fromisoformat(d).month == target.month and r['weekday'] == target.weekday()]
    exact = next((row for row in same_month if row[0] == expected.isoformat()), None)
    chosen = exact or (min(same_month, key=lambda row: abs((date.fromisoformat(row[0])-expected).days)) if same_month else None)
    if chosen:
        result = aggregate([chosen])
        comparison = [row for row in same_month if row[0] != chosen[0]]
        comparison = sorted(comparison, key=lambda row: abs((date.fromisoformat(row[0])-date.fromisoformat(chosen[0])).days))[:1]
        result['history'] = [{**r, 'role': 'Baseline' if r['date'] == chosen[0] else 'Comparison only'}
                             for r in aggregate([chosen]+comparison)['history']]
        label = ('Prior-year matching weekday and week of month' if exact else
                 'Fallback: matching prior-year date missing; nearest same-month weekday')
        baseline = chosen[0]
    else:
        result = dict(demand(target.weekday()))
        result['history'] = [{**r, 'role': 'Fallback weekday history'} for r in result['history']]
        label = 'Fallback: no prior-year same-month weekday records; available weekday average'
        baseline = None
    result['basis'] = {'method': label, 'baseline_date': baseline,
                       'expected_date': expected.isoformat(), 'growth_pct': 0,
                       'comparison_dates': [r['date'] for r in result['history'] if r['role'] == 'Comparison only']}
    return result


def defaults(service_date):
    d = forecast(service_date)
    return dict(daily_covers=d['diners'], pickup_orders=d['pickup'], delivery_orders=d['delivery'])


def origin_for(rng, service_date, hour, channel):
    evidence = demand(service_date) if isinstance(service_date, int) else forecast(service_date)
    rows = [b for b in evidence['bins'] if b['channel'] == channel and b['hour'] == hour]
    if not rows:
        rows = [b for b in evidence['bins'] if b['channel'] == channel]
    if not rows:
        rows = [b for b in DATA['channels'] if b['channel'] == channel]
    if not rows:
        return 'Unspecified', 'unresolved'
    r = rng.choices(rows, weights=[b['count'] for b in rows])[0]
    return r['origin'], r['classification']


def recipe(item):
    """Map every item to shared operations. Document rules take priority over research."""
    name, group = item['name'], item['group']
    n, g = name.lower(), group.lower()
    components = []
    basis = 'Estimate: shared recipe family; original document governs raw starts and curry stirring.'
    family = 'Assembly'
    ops = [('Expo', 1, 1)]
    if 'catering' in g:
        # Model a catering unit as six portions; the export does not disclose tray yields.
        family = 'Catering'
    if any(x in g for x in ('beer', 'wine', 'liquor', 'beverage')) or any(x in n for x in ('lassi', 'soda', 'water', 'cocktail')) or 'tea' in n.split():
        ops = [('Expo', 1, 1)]; family = 'Beverages'
    elif 'utensil' in n or 'condiment' in g:
        ops = [('Expo', .5, .5)]; family = 'Condiments and utensils'
    elif 'salad' in n or n == 'onion lemon chilli plate':
        ops = [('Expo', (1, 3), 1)]; family = 'Cold assembly'
    elif 'dessert' in g:
        ops = [('Expo', 2, 1)]; family = 'Desserts'
    elif 'bread' in g or any(x in n for x in ('naan', 'roti', 'paratha')):
        family = 'Breads'
        ops = [('Naan bench', 2, 2), ('Tandoor wall', 2, 0), ('Bread finish', 1, 1)]
        basis = 'Document: naan 2 min shaping/loading, 2 oven, 1 finishing; estimate for bread variants.'
        if n in ('poori', 'bhatura'):
            ops = [('Naan bench', 2, 2), ('Vegetarian fryer', (3, 5), 1)]
    elif 'tandoori dishes' in g:
        family = 'Tandoor meats'
        ops = [('Tandoor', (20, 30), 3)]
        basis = 'Document: all tandoor meats start raw, 20–30 equipment min. Estimate: 3 hands-on min.'
        if 'platter' in n:
            ops *= 2
            basis += ' Platter: two sequential assorted portions estimated; contents unknown.'
    elif 'mo:mo' in g or 'mo:mo' in n or 'mo:mo' in n.replace(' ', ''):
        family = 'Momo'
        vegetarian = 'vegetable' in n
        if 'fried' in n:
            ops = [('Vegetarian fryer' if vegetarian else 'Non-vegetarian fryer', (8, 12), 2)]
            if 'chili' in n:
                ops += [('Appetizer burner', (2, 4), 'continuous')]
        else:
            ops = [('Momo steamer', (12, 15), 2)]
        basis = 'Research: steamed momo 12–15 min. Estimate: raw-start frying 8–12 min, chili finish 2–4 min, labor.'
    elif 'samosa' in g or 'pakora' in g:
        family = 'Fried appetizers'
        meat = any(x in n for x in ('chicken', 'lamb', 'shrimp'))
        ops = [('Non-vegetarian fryer' if meat else 'Vegetarian fryer', (5, 8), 2)]
    elif 'biryani' in n:
        family = 'Biryani'
        # Raw protein cooking and rice assembly are distinct from the sealed finish.
        ops = [('Stock pot', (60, 90) if any(x in n for x in ('goat', 'lamb')) else (20, 30), 5),
               ('Curry burner', 3, 3), ('Stock pot', 30, 2)]
        components = ['Rice']
        basis = 'Research: sealed dum finish 30 min. Estimate: raw protein/vegetable prep and labor; pot occupancy.'
    elif 'rice' in n or 'pulav' in n:
        family = 'Rice'
        ops = [('Expo', 1, 1)] if n == 'steamed basmati rice' else [('Appetizer burner', (3, 5), 2)]
        components = ['Rice']
    elif 'curr' in g or 'entrée' in g or 'entree' in g or any(x in n for x in ('khasi', 'khukura', 'daal')):
        family = 'Curries'
        finish = (12, 15) if any(x in n for x in ('tadka', 'kadhai', 'chili')) else (5, 8)
        ops = [('Curry burner', finish, 'continuous')]
        components = ['Curry base', 'Rice']
        if any(x in n for x in ('lamb', 'goat', 'khasi')):
            ops.insert(0, ('Stock pot', (60, 90), 6))
        elif 'dal makhani' in n:
            ops.insert(0, ('Stock pot', (90, 120), 8))
        basis = 'Document: prepared curry base, included rice, 5–8 min continuous stirring; extra steps about 15 min.'
        if name in CURRY_TIKKA_DISHES:
            components.append(CURRY_TIKKA)
            basis += ' Scenario: use shared cooked tikka from a finite tandoor batch.'
        if len(ops) > 1 and ops[0][0] == 'Stock pot':
            basis += ' Estimate: elapsed time and handling for shared long-cook preparation.'
    elif 'combo' in g:
        family = 'Combinations'
        ops = [('Curry burner', (5, 8), 'continuous'), ('Naan bench', 2, 2), ('Tandoor wall', 2, 0), ('Bread finish', 1, 1)]
        if 'non-vegetarian' in n:
            ops.insert(0, ('Tandoor', (20, 30), 3))
        components = ['Curry base', 'Rice']
        basis = 'Estimate: combo = curry, included rice and naan; raw tandoor meat in nonvegetarian combo.'
    elif any(x in g for x in ('chow mein', 'chilli', 'choila', 'soups')):
        family = 'Appetizer burner dishes'
        ops = [('Appetizer burner', (8, 12), 'continuous')]
    elif group == 'Open items':
        family = 'Unspecified open items'
        ops = [('Appetizer burner', (5, 10), 3)]
        basis = 'Estimate: unidentified open item; conservative generic cooked-item workload, not a known recipe.'
    portions = 6 if 'catering' in g else 1
    if '1pc' in n.replace(' ', '') or family == 'Condiments and utensils':
        portions = 1
    return {**item, 'family': family, 'steps': ops, 'components': components,
            'portions': portions, 'basis': basis, 'source': 'Toast quantity; ' + basis,
            'is_entree': family in ('Curries', 'Biryani', 'Tandoor meats', 'Momo', 'Appetizer burner dishes', 'Combinations')
                         and portions == 1}


# Explicit batch estimates; service finishing remains separate from bulk preparation.
BATCH_SPECS = {
    CURRY_TIKKA: {'station': 'Tandoor', 'elapsed': (20, 30), 'hands': 16, 'yield': 8, 'positions': 8},
}

def separate_batch_preparation(item):
    pots = [op for op in item['steps'] if op[0] == 'Stock pot']
    if not pots:
        return item
    n = item['name'].lower()
    protein = next((p for p in ('goat', 'lamb', 'chicken', 'shrimp') if p in n),
                   'goat' if 'khasi' in n else 'vegetable')
    component = ('Prepared '+protein+' biryani' if item['family'] == 'Biryani' else
                 'Cooked black lentils' if 'dal makhani' in n else 'Slow-cooked '+protein)
    elapsed = tuple(sum(op[1][i] if isinstance(op[1],tuple) else op[1] for op in pots) for i in (0,1))
    BATCH_SPECS[component] = {'elapsed': elapsed, 'hands': sum(op[2] for op in pots), 'yield': 12}
    return {**item, 'steps': [op for op in item['steps'] if op[0] != 'Stock pot'],
            'components': item['components']+[component],
            'basis': item['basis']+' Bulk pot stage moved to shared preparation; 12-portion batch yield is an estimate.',
            'source': 'Toast quantity; bulk preparation and finishing model; batch yield estimated.'}


def production_dependencies(item):
    """Dependencies are within a component, not between independent meal components."""
    dependencies = [[i-1] if i else [] for i in range(len(item['steps']))]
    if item['family'] == 'Combinations':
        bread = next(i for i, step in enumerate(item['steps']) if step[0] == 'Naan bench')
        dependencies[bread] = []
    if item['family'] == 'Tandoor meats' and 'platter' in item['name'].lower():
        dependencies = [[] for _ in item['steps']]
        item['basis'] = item['basis'].replace('two sequential assorted portions', 'two independently cooked assorted portions')
        item['source'] = 'Toast quantity; ' + item['basis']
    return {**item, 'step_dependencies': dependencies}


CATALOG = [production_dependencies(separate_batch_preparation(recipe(i))) for i in DATA['items']]
BY_NAME = {r['name']: r for r in CATALOG}
