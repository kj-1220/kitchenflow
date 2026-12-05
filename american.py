"""Anonymous sports-grill scenario inputs. All numerical inputs are explicit estimates."""
from datetime import date
from functools import lru_cache

VERSION = 'american-v5'
# LG500 manufacturer reference: 3 lb per basket. Piece mass and unit count
# are scenario estimates, not measurements of the reference restaurant.
FRYER_UNITS = 6
BASKETS_PER_FRYER = 2
WING_PIECES_PER_BASKET = 24
LUNCH_COOKS = 8
DINNER_COOKS = 14


def roster(minute, cooks):
    """Fixed station coverage; one shared lead, specialists, separate packers."""
    cold = min(6 if minute >= 16*60 else 3, max(0, (cooks-1)//2))
    roles = [('Working lead', {'hot', 'cold', 'prep'})]
    roles += [(f'Hot cook {i+1}', {'hot', 'prep'}) for i in range(max(0, cooks-cold-1))]
    roles += [(f'Finishing cook {i+1}', {'cold'}) for i in range(cold)]
    roles += [(f'Packer {i+1}', {'packing'}) for i in range(4 if minute >= 16*60 else 2)]
    if minute < 12*60 or 15*60 <= minute < 18*60:
        roles.append(('Prep cook', {'prep'}))
    return roles
# Guests (not tickets), pickup tickets, delivery tickets per full day.
WEEKLY_TARGETS = [
    dict(daily_covers=280, pickup_orders=100, delivery_orders=170),
    dict(daily_covers=320, pickup_orders=65, delivery_orders=95),
    dict(daily_covers=320, pickup_orders=65, delivery_orders=95),
    dict(daily_covers=300, pickup_orders=110, delivery_orders=180),
    dict(daily_covers=460, pickup_orders=90, delivery_orders=120),
    dict(daily_covers=580, pickup_orders=75, delivery_orders=100),
    dict(daily_covers=520, pickup_orders=75, delivery_orders=100),
]
# Relative hourly intensity anchors at 11:30 AM, 12:30 PM, ... 9:30 PM.
# These are declared scenario estimates, NOT empirical hourly observations.
# Monday/Thursday channel emphasis is a project decision. Friday runs later;
# Saturday has a broad lunch; Sunday shifts earlier. Each channel is separate.
DAY_PATTERNS = [
    dict(label='Monday · online evening emphasis',
         note='A smaller lunch, an afternoon lull, and online demand concentrated around dinner.',
         dine=(4, 12, 10, 5, 3, 6, 15, 22, 15, 6, 2),
         pickup=(3, 8, 6, 3, 3, 8, 19, 24, 16, 7, 3),
         delivery=(2, 6, 5, 3, 3, 7, 18, 25, 19, 9, 3)),
    dict(label='Tuesday · balanced weekday',
         note='Lunch and dinner peaks with a quieter mid-afternoon.',
         dine=(4, 14, 12, 5, 3, 6, 14, 21, 14, 5, 2),
         pickup=(4, 12, 9, 4, 3, 7, 18, 22, 14, 5, 2),
         delivery=(2, 8, 7, 3, 3, 7, 19, 24, 17, 7, 3)),
    dict(label='Wednesday · balanced weekday',
         note='Lunch remains moderate; dinner builds from late afternoon.',
         dine=(4, 13, 11, 5, 3, 7, 15, 21, 14, 5, 2),
         pickup=(3, 11, 8, 4, 3, 8, 19, 22, 14, 6, 2),
         delivery=(2, 7, 6, 3, 3, 8, 20, 24, 17, 7, 3)),
    dict(label='Thursday · online evening emphasis',
         note='Online ordering builds before dinner and stays stronger into the evening.',
         dine=(3, 11, 10, 5, 3, 6, 14, 22, 17, 7, 2),
         pickup=(3, 8, 6, 3, 3, 7, 18, 24, 17, 8, 3),
         delivery=(2, 5, 5, 3, 3, 6, 17, 25, 20, 10, 4)),
    dict(label='Friday · later dinner',
         note='A stronger evening with a later dinner peak and a longer tail.',
         dine=(3, 9, 8, 4, 3, 6, 13, 20, 21, 10, 3),
         pickup=(3, 9, 7, 4, 3, 6, 16, 22, 19, 8, 3),
         delivery=(2, 6, 5, 3, 3, 6, 16, 23, 21, 10, 5)),
    dict(label='Saturday · dine-in emphasis',
         note='A broader lunch and afternoon, followed by a strong dinner service.',
         dine=(5, 11, 14, 10, 7, 7, 12, 16, 11, 5, 2),
         pickup=(4, 10, 12, 8, 5, 6, 15, 19, 13, 6, 2),
         delivery=(3, 8, 10, 7, 5, 6, 16, 21, 15, 6, 3)),
    dict(label='Sunday · earlier dine-in emphasis',
         note='A stronger midday period and earlier dinner, tapering sooner at night.',
         dine=(6, 14, 16, 11, 8, 9, 14, 13, 6, 2, 1),
         pickup=(5, 12, 13, 8, 5, 9, 19, 17, 8, 3, 1),
         delivery=(3, 9, 10, 7, 5, 10, 21, 20, 10, 4, 1)),
]


def smooth_shares(anchors):
    """Minute-resolution linear intensity, tapering at opening/closing.

    Normalize over the full profile hours to set the per-minute intensity.
    Minute 0 has zero mass. Intake ends at each channel's cutoff.
    """
    points = [(0, 0)] + [(30+60*i, value) for i, value in enumerate(anchors)] + [(660, 0)]
    weights = []
    segment = 0
    for minute in range(660):
        while minute > points[segment+1][0]:
            segment += 1
        left, right = points[segment:segment+2]
        weights.append(left[1]+(right[1]-left[1])*(minute-left[0])/(right[0]-left[0]))
    total = sum(weights)
    minutes = tuple(value/total for value in weights)
    hours = tuple(sum(minutes[i*60:(i+1)*60]) for i in range(11))
    return minutes, hours


@lru_cache(maxsize=7)
def demand_curves(weekday):
    pattern = DAY_PATTERNS[weekday]
    return {channel: smooth_shares(pattern[key])
            for channel, key in [('Dine-in', 'dine'), ('Pickup', 'pickup'), ('Delivery', 'delivery')]}


# Profile fallback only; a selected date always uses demand_curves(weekday).
DINE_SHARES = demand_curves(0)['Dine-in'][1]
STATIONS = {'Grill': (12, 'hot'), 'Fry': (FRYER_UNITS*BASKETS_PER_FRYER, 'hot'), 'Cold': (3, 'cold'),
            'Sauce / finish': (6, 'cold'), 'Expo': (5, 'cold'),
            'Packing': (4, 'packing'), 'Prep': (1, 'prep')}
BATCHES = {'Vegetables': {'elapsed': 15, 'hands': 12, 'yield': 40},
           'Sauce portions': {'elapsed': 10, 'hands': 8, 'yield': 60}}
FRIES = 'Prepared fries'
# Scenario estimates for a shared basket load and a short quality holding window.
FRIES_BATCH = {'elapsed': 4, 'hands': 1.5, 'yield': 6, 'hold_minutes': 7}


def recipe(name, family, steps, weight, components=('Vegetables',), batches=1, assembly_hands=.6):
    return dict(name=name, family=family, steps=steps, weight=weight,
                components=list(components), batches=batches, assembly_hands=assembly_hands,
                basis='Scenario estimate; elapsed station time and hands-on labor are separate.'
                      + (' Baskets hold up to 24 estimated two-ounce pieces. Compatible waiting wings may share cooking; each order keeps its own finishing and handoff.' if family == 'Wings' else ''))


# First four indices retained for explicit routing checks. Non-wing cooking steps
# run in parallel, then assembly; wing batches each fry then sauce in sequence.
CATALOG = [
    recipe('Burger & fries', 'Burgers', [('Grill', 8, 2)], 12, ('Vegetables', FRIES)),
    recipe('Grilled chicken & salad', 'Chicken', [('Grill', 10, 2.5), ('Cold', 2, 1.5)], 5),
    recipe('Fried chicken & slaw', 'Chicken', [('Fry', 9, 2), ('Cold', 1, .8)], 6),
    recipe('House salad', 'Salads', [('Cold', 3, 2.5)], 4),
]
for kind, elapsed in [('Bone-in', 14), ('Boneless', 8)]:
    for pieces, weight in [(6, 12), (12, 10), (18, 5)]:
        CATALOG.append(recipe(f'{kind} wings · {pieces} pieces', 'Wings',
                              [('Fry', elapsed, 2), ('Sauce / finish', 2, 1.5)],
                              weight, ('Sauce portions',), (pieces + WING_PIECES_PER_BASKET - 1)//WING_PIECES_PER_BASKET))
        CATALOG[-1]['pieces'] = pieces
        CATALOG[-1]['basket_capacity'] = WING_PIECES_PER_BASKET
CATALOG += [
    recipe('Cheeseburger', 'Burgers', [('Grill', 8, 2)], 8),
    recipe('Double burger', 'Burgers', [('Grill', 10, 3)], 4),
    recipe('Grilled chicken sandwich', 'Chicken', [('Grill', 10, 2.5)], 6),
    recipe('Crispy chicken sandwich', 'Chicken', [('Fry', 9, 2)], 8),
    recipe('Chicken tenders', 'Chicken', [('Fry', 8, 2)], 7),
    recipe('Chicken wrap', 'Chicken', [('Grill', 10, 2), ('Cold', 3, 2)], 4),
    recipe('Chicken quesadilla', 'Grill plates', [('Grill', 10, 3)], 4),
    recipe('Vegetable quesadilla', 'Grill plates', [('Grill', 6, 2)], 3),
    recipe('Chicken garden salad', 'Salads', [('Grill', 10, 2), ('Cold', 3, 2.5)], 4),
    recipe('Fries', 'Sides and starters', [], 6, (FRIES,)),
    recipe('Onion rings', 'Sides and starters', [('Fry', 5, 1)], 4, ()),
    recipe('Cheese sticks', 'Sides and starters', [('Fry', 5, 1)], 4, ()),
    recipe('Loaded fries', 'Sides and starters', [], 4, ('Vegetables', FRIES), assembly_hands=.8),
    recipe('Slaw', 'Sides and starters', [('Cold', 2, 1.5)], 3),
]
BY_NAME = {r['name']: r for r in CATALOG}


def offered_menu(rng, channel, size):
    """Draw food before admission, so rejecting an order cannot change later food."""
    weights = [r['weight'] if channel != 'Dine-in' or r['family'] != 'Sides and starters' else 0
               for r in CATALOG]
    return rng.choices(range(len(CATALOG)), weights=weights, k=size)


def plan(seats, service_date, diners, pickup, delivery, *, seating_minutes, order_minutes):
    weekday = date.fromisoformat(service_date).weekday()
    label = 'Online-heavy' if weekday in (0, 3) else 'Dine-in-heavy' if weekday >= 5 else 'Balanced'
    curves = demand_curves(weekday)
    windows = (('Dine-in', 'diners', diners, seating_minutes),
               ('Pickup', 'pickup', pickup, order_minutes),
               ('Delivery', 'delivery', delivery, order_minutes))
    shares = {}
    expected_arrivals = {}
    for channel, key, demand, cutoff in windows:
        rates, _ = curves[channel]
        hours = [sum(rates[start:min(start+60, cutoff)]) for start in range(0, len(rates), 60)]
        in_window = sum(hours)
        expected_arrivals[key] = demand*in_window
        shares[channel] = [hour/in_window for hour in hours]

    # Dine-in contributes one ticket per party, alongside pickup and delivery tickets.
    parties = expected_arrivals['diners']/2.91
    pickups = expected_arrivals['pickup']
    deliveries = expected_arrivals['delivery']
    tickets = parties + pickups + deliveries
    combined = [(parties*shares['Dine-in'][i] + pickups*shares['Pickup'][i] + deliveries*shares['Delivery'][i])/tickets
                for i in range(11)] if tickets else shares['Dine-in']
    pattern = DAY_PATTERNS[weekday]
    return dict(diners=diners, pickup=pickup, delivery=delivery, history=[], expected_arrivals=expected_arrivals,
                hourly_shares=combined, channel_shares=shares, scenario_label=label,
                demand_pattern=pattern['label'], demand_description=pattern['note'],
                demand_kind='scenario',
                history_label=f'{label} planned demand — scenario assumptions, not historical observations',
                input_version=VERSION,
                hourly=[dict(hour=h, diners=round(expected_arrivals['diners']*shares['Dine-in'][i], 1),
                             online_orders=round(pickups*shares['Pickup'][i]+deliveries*shares['Delivery'][i], 1),
                             cooks=LUNCH_COOKS if h < 16 else DINNER_COOKS) for i, h in enumerate(range(11, 22))],
                lunch_cooks=LUNCH_COOKS, dinner_cooks=DINNER_COOKS, labor_hours=162,
                staffing_note='8 line cooks before 4 PM; 14 after. Finishing specialists: 3 / 6, plus the shared lead. Packers: 2 / 4. Prep support: 11 AM–noon and 3–6 PM.',
                equipment_note='Six twin-basket fryers share 12 baskets. Fries cook in shared batches and are held briefly for service. Compatible raw wings can share a load in the same fryers.',
                seat_turns=round(diners/seats, 2),
                demand_targets=dict(diners=diners, pickup=pickup, delivery=delivery),
                sources=[dict(label='Scenario assumptions and model', url='/documentation')], closed=False)
