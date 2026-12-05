"""Kitchen capacity scheduler and local app control; no live provider integration."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
import american
from copy import copy, deepcopy
from datetime import date
from functools import lru_cache
import math
import random

from kitchenflow import sample_poisson
from operating_policy import baseline_policy
from restaurant import INDIAN, PROFILES, service_defaults
from toast_data import DATA, CATALOG, BY_NAME, BATCH_SPECS, CURRY_TIKKA, forecast as toast_forecast, origin_for

STEP_MINUTES = 5
SEATING_CUTOFF_BEFORE_CLOSE = 30
ORDER_CUTOFF_BEFORE_CLOSE = 15
PLATFORM_NAMES = ('DoorDash', 'Uber Eats', 'Grubhub')
CAPACITY_WINDOW = 15  # rolling resource budget; not a user-entered wait-time policy
PERSISTENCE_CHECKS = 2
INDIAN_PLATING_MINUTES_PER_DISH = .6  # Earlier app estimate in the restaurant worksheet.
PACKING_HANDOFF_MINUTES = 20 / 60
NAAN_STAGES = frozenset(('Naan bench', 'Tandoor wall', 'Bread finish'))
INDIAN_STEAMER_BASKETS = 7  # Pradeep tabletop reference, one modeled serving per basket.
INDIAN_FRYER_BASKET_OZ = 24  # Pitco SELV14 comparison: 1.5 lb in one basket.
INDIAN_FRIED_SERVING_OZ = 8  # Conservative serving-mass estimate for the comparison load.


def indian_appetizer_load(recipe, station):
    if station == 'Momo steamer':
        limit = INDIAN_STEAMER_BASKETS
    elif station in ('Vegetarian fryer', 'Non-vegetarian fryer') and recipe['family'] in ('Fried appetizers', 'Momo'):
        limit = INDIAN_FRYER_BASKET_OZ // INDIAN_FRIED_SERVING_OZ
    else:
        return None
    return station, recipe['name'], limit

# Each operation: station, elapsed equipment minutes, hands-on cook minutes.
# American catalog and complete Toast-derived Indian catalog share the scheduler.
MENUS = {
    'American': [(r['name'], r['steps'], r['components']) for r in american.CATALOG],
    'Indian': [(r['name'], r['steps'], r['components']) for r in CATALOG],
}
INCLUDED_NAAN = ('Garlic Naan', BY_NAME['Garlic Naan']['steps'], BY_NAME['Garlic Naan']['components'])

# Group names here also identify the skills needed to operate each station.
# One oven: bread occupies its wall; meat occupies skewer positions.
# Eight skewers is a literature-based scenario, not the unidentified oven's rating.
INDIAN_STATIONS = {
    'Tandoor': (8, 'tandoor'), 'Tandoor wall': (12, 'tandoor'),
    'Naan bench': (1, 'tandoor'), 'Bread finish': (1, 'tandoor'),
    'Curry burner': (4, 'curry'), 'Appetizer burner': (1, 'appetizer'),
    'Momo steamer': (1, 'appetizer'), 'Vegetarian fryer': (1, 'appetizer'),
    'Non-vegetarian fryer': (1, 'appetizer'), 'Stock pot': (2, 'prep'),
    'Expo': (2, 'expo'), 'Packing': (1, 'packing'),
}


def clock(minute):
    hour, mins = divmod(minute % 1440, 60)
    return f'{hour % 12 or 12}:{mins:02d} {"AM" if hour < 12 else "PM"}'


def station_specs(cuisine):
    if cuisine == INDIAN:
        return {name: {'slots': slots, 'group': group} for name, (slots, group) in INDIAN_STATIONS.items()}
    return {name: {'slots': slots, 'group': group} for name, (slots, group) in american.STATIONS.items()}


def indian_plan(seats, day, diners, pickup, delivery):
    closed = day.weekday() in PROFILES[INDIAN]['closed_weekdays']
    if closed:
        diners = pickup = delivery = 0
    # Five full-time roles across service and two evening roles (5–9 PM).
    hours = 0 if closed else 5*11 + 2*4
    evidence = toast_forecast(day.isoformat())
    shares = evidence['channel_shares']
    return {'diners': diners, 'pickup': pickup, 'delivery': delivery,
            'unknown': 0 if closed or not (diners+pickup+delivery) else evidence['unknown'],
            'history': evidence['history'], 'hourly_shares': evidence['hourly_shares'],
            'channel_shares': shares, 'history_label': evidence['basis']['method'],
            'demand_basis': evidence['basis'],
            'hourly': [{'hour': hour, 'diners': round(diners*shares['Dine-in'][i], 1),
                       'online_orders': round(pickup*shares['Pickup'][i]+delivery*shares['Delivery'][i], 1),
                       'cooks': 0 if closed else 3} for i, hour in enumerate(range(10, 21))],
            'lunch_cooks': 0 if closed else 3, 'dinner_cooks': 0 if closed else 3,
            'labor_hours': hours,
            'seat_turns': round(diners/seats, 2),
            'demand_targets': {'diners': diners, 'pickup': pickup, 'delivery': delivery},
            'sources': [{'label': 'Original restaurant assumptions', 'url': '/restaurant-assumptions.pdf'},
                        {'label': 'Model, Toast mapping and assumptions', 'url': '/documentation'}],
            'toast': {'period': DATA['period'], 'orders': DATA['nonvoid_orders'],
                      'channels': DATA['channels'], 'limitations': DATA['limitations']}, 'closed': closed}



@lru_cache(maxsize=128)
def _plan(cuisine, seats, service_date, daily_covers, pickup_orders, delivery_orders):
    day = date.fromisoformat(service_date)
    if cuisine == INDIAN:
        return indian_plan(seats, day, daily_covers, pickup_orders, delivery_orders)
    profile = PROFILES[cuisine]
    service_minutes = (profile['close_hour'] - profile['open_hour'])*60
    return american.plan(seats, service_date, daily_covers, pickup_orders, delivery_orders,
                         seating_minutes=service_minutes-SEATING_CUTOFF_BEFORE_CLOSE,
                         order_minutes=service_minutes-ORDER_CUTOFF_BEFORE_CLOSE)


def make_plan(cuisine='Indian', seats=None, service_date='2026-12-07', daily_covers=None, pickup_orders=None, delivery_orders=None):
    values = service_defaults(cuisine, service_date)
    for key, override in [('seats', seats), ('daily_covers', daily_covers), ('pickup_orders', pickup_orders),
                          ('delivery_orders', delivery_orders)]:
        if override is not None:
            values[key] = override
    plan = deepcopy(_plan(cuisine, service_date=service_date, **values))
    plan['sources'].extend([
        {'label': 'DoorDash · Busy Mode and order pacing', 'url': 'https://merchants.doordash.com/en-us/learning-center/restaurant-staffing-shortages'},
        {'label': 'Grubhub · Confirming prep time', 'url': 'https://get.grubhub.com/help-center/improving-food-on-time-rate/'},
        {'label': 'Grubhub · Starting and stopping orders', 'url': 'https://get.grubhub.com/help-center/start-stop-grubhub-orders/'},
        {'label': 'Grubhub · Delivery ETA busy intervals', 'url': 'https://developer.grubhub.com/docs/7tziHSmyEsGZuUXGGr36mT/busy-mode-intervals'},
        {'label': 'Uber Eats · Busy Mode, order delays and pauses', 'url': 'https://merchants.ubereats.com/us/en/academy/storefront/'},
    ])
    plan['cuisine'] = cuisine
    profile = PROFILES[cuisine]
    start = 17 if cuisine == INDIAN else profile['open_hour']
    split = 17 if cuisine == INDIAN else 16
    plan['service_date'] = service_date
    plan['service_window'] = dict(open_hour=profile['open_hour'], close_hour=profile['close_hour'],
                                  playback_start_hour=start, title='Dinner Service' if start >= 17 else 'Full-Day Service',
                                  shifts=[dict(start=profile['open_hour'], end=split, cooks=plan['lunch_cooks']),
                                          dict(start=split, end=profile['close_hour'], cooks=plan['dinner_cooks'])])
    plan['menu'] = [r['name'] for r in CATALOG] if cuisine == INDIAN else [r['name'] for r in american.CATALOG]
    return plan


class Demo:
    def __init__(self, config):
        self.config = dict(config)
        self.calibration = config.get('_calibration')
        self.indian = config['cuisine'] == INDIAN
        self.policy = (self.calibration or {}).get('policy', baseline_policy(config['cuisine']))
        self.fast = config.get('_fast', False)
        self.dispatch_rule = config.get('_dispatch_rule', 'current')
        self.schedule_admission = config.get('intervention') == 'auto' and not config.get('_legacy_admission', False)
        self.search_dispatch = self.indian and self.schedule_admission and config.get('_search_dispatch', True)
        self.last_admission = None
        self.admission_refusals = Counter()
        self.weekday = date.fromisoformat(config['service_date']).weekday()
        self.profile = PROFILES[config['cuisine']]
        self.plan = make_plan(**{key: config[key] for key in ('cuisine', 'seats', 'service_date', 'daily_covers', 'pickup_orders', 'delivery_orders')})
        self.has_forecast_demand = any(self.plan.get(key, 0) for key in ('diners', 'pickup', 'delivery', 'unknown'))
        self.start_hour = self.plan['service_window']['playback_start_hour']
        if config.get('time_range') in ('all_day', 'afternoon'):
            self.start_hour = self.profile['open_hour']
        self.total_steps = (self.profile['close_hour'] - self.start_hour)*60//STEP_MINUTES
        self.dinner_hour = self.plan['service_window']['shifts'][1]['start']
        if config['cooks'] is not None:
            difference = config['cooks']-self.plan['dinner_cooks']
            dinner_hours = self.profile['close_hour'] - self.dinner_hour
            self.plan['labor_hours'] += difference*dinner_hours
        self.rng = random.Random(config['seed'])
        self.menu_rng = random.Random(config['seed'] + 2)
        self.offered_menu_rng = random.Random(config['seed'] + 5)
        self.offered_menu_counts = Counter()
        self.origin_rng = random.Random(config['seed'] + 3)
        self.specs = station_specs(config['cuisine'])
        self.batch_specs = american.BATCHES
        if self.indian:
            self.specs['Tandoor']['slots'] = config.get('_tandoor_skewers', 8)
            self.batch_specs = dict(BATCH_SPECS)
            tikka = BATCH_SPECS[CURRY_TIKKA]
            portions = min(tikka['yield'], self.specs['Tandoor']['slots'])
            self.batch_specs[CURRY_TIKKA] = dict(tikka, positions=portions, hands=tikka['hands']*portions/tikka['yield'])
            self.batch_specs[CURRY_TIKKA]['yield'] = portions
        self.minute = self.profile['open_hour']*60
        self.step_number = 0
        self.complete = False
        self.close_minute = self.profile['close_hour']*60
        self.seating_cutoff = self.close_minute - SEATING_CUTOFF_BEFORE_CLOSE
        self.order_cutoff = self.close_minute - ORDER_CUTOFF_BEFORE_CLOSE
        self.open_at_intake_cutoff = 0
        self.open_at_close = 0
        self.tickets = []
        self.dishes = []
        self.tasks = []
        self.parties = []
        self.waitlist = []
        self.events = []
        self.pending = []
        self.pending_controls = []
        self.external_platform_control = False
        self.control_target = 'Accepting Orders'
        self.control_history = []
        self.timeline = []
        self.worker_activity = []
        self.platforms = {name: {'last_notification': None, 'received_at': None, 'notification_ids': [], 'order_state': 'Accepting Orders', 'command_ids': []}
                          for name in PLATFORM_NAMES}
        self.overloaded = False
        self.ordering_paused = False
        self.auto_growth_checks = 0
        self.pause_recovery_checks = 0
        self.growth_checks = 0
        self.recovery_checks = 0
        self.guests_seated_total = 0
        self.next_id = 0
        self.arrivals = Counter()
        self.online_demand = Counter()
        self.demand_rng = random.Random(config["seed"] + 1)
        self.served_tickets = 0
        self.last_ticket_ready = None
        self.recovery_counts = Counter()
        self.completed_before_limit = Counter()
        self.completed_durations = []
        self.channel_durations = {channel: [] for channel in ('Dine-in', 'Pickup', 'Delivery', 'Unknown')}
        self.completed_dishes = 0
        self.unseated = 0
        self.guest_arrivals = 0
        self.patience_rng = random.Random(config['seed'] + 4)
        # Mixed table sizes; exactly the configured number of seats.
        capacities = [2]*3 + [6]*2 if self.indian else [2]*6 + [6]*3
        remaining = config['seats']-sum(capacities)
        capacities += [4]*(remaining//4)
        if remaining % 4:
            capacities.append(remaining % 4)
        self.tables = [{'id': i+1, 'seats': size, 'party_id': None} for i, size in enumerate(capacities)]
        menu = MENUS[config['cuisine']]
        uses = Counter(c for _, _, components in menu for c in components)
        online = self.plan['pickup'] + self.plan['delivery']
        if self.indian:
            total_units = sum(r['quantity']*r['portions'] for r in CATALOG)
            curry_share = sum(r['quantity']*r['portions'] for r in CATALOG if 'Curry base' in r['components'])/total_units
            curry_portions = self.plan['diners']*.7 + online*4.5*curry_share
            self.pars = {c: max(30, round(curry_portions*.55)) for c in sorted(uses)}
        else:
            expected_dishes = self.plan['diners']*1.15 + online*1.8
            self.pars = {c: max(30, round(expected_dishes*.55*uses[c]/len(menu))) for c in sorted(uses)}
        if not self.indian:
            self.pars = {'Vegetables': 80, 'Sauce portions': 120}
        self.stock = dict(self.pars)
        if not self.indian:
            self.stock[american.FRIES] = 0
            self.held_fries = deque()
        if self.indian:
            # Forecast inventory, not a fresh long-cook pot for each customer.
            total_weight = sum(r['quantity'] for r in CATALOG)
            for component, spec in self.batch_specs.items():
                share = sum(r['quantity']*r['portions'] for r in CATALOG if component in r['components'])/total_weight
                expected = (self.plan['diners'] + online*4.56)*share
                self.pars[component] = max(spec['yield'], math.ceil(expected/spec['yield'])*spec['yield'])
                if component == CURRY_TIKKA:
                    self.pars[component] = spec['yield']
                    self.tikka_share = share
                self.stock[component] = 0
            if not self.has_forecast_demand:
                self.pars = dict.fromkeys(self.pars, 0)
                self.stock = dict(self.pars)
        self.prep_batches = Counter()
        self.preopening_batches = {}
        self.preparing = False
        self.preparation_minutes = 0
        if self.indian and self.has_forecast_demand:
            # Schedule the finite opening pars with the same pots and cooks.
            # Work backwards from opening rather than cutting bulk prep off at
            # an arbitrary four hours and making the first guest wait for it.
            budget = sum(math.ceil(self.pars[c]/spec['yield']) *
                         (math.ceil(max(spec['elapsed'])) + math.ceil(spec['hands']) + 2)
                         for c, spec in self.batch_specs.items())
            self.minute = self.profile['open_hour']*60 - budget
            self.preparing = True
            while any(self.stock[c] < self.pars[c] for c in self.batch_specs):
                self.minute += 1
                self.preparation_minutes += 1
                self._produce()
                if self.preparation_minutes > budget:
                    raise RuntimeError('Opening preparation could not finish within its resource budget')
            shift = self.profile['open_hour']*60 - self.minute
            for task in self.tasks:
                task['created'] += shift
                for field in ('started_at', 'finished_at'):
                    if field in task:
                        task[field] += shift
            self.minute += shift
            self.preparing = False
            self.preopening_batches = dict(self.prep_batches)
        # Later views carry forward the same controlled service as all-day runs.
        self.current = self.kitchen_snapshot()
        self.previous_work = self.current['unfinished_work']
        for _ in range((self.start_hour-self.profile['open_hour'])*60//STEP_MINUTES):
            if self.config.get('intervention') == 'auto':
                self.step()
            else:
                for _ in range(STEP_MINUTES):
                    self._minute()
        self.step_number = 0
        self.arrivals.clear()
        self.estimate_open_tickets()
        self.current = self.kitchen_snapshot()
        self.previous_work = self.current['unfinished_work']
        self.note('MONITOR', 'Service ready', 'Service includes work carried over from earlier hours.' if self.start_hour > self.profile['open_hour'] else 'Monitoring starts at opening, before the first orders arrive.')
        self.note('MONITOR', 'Capacity monitoring active', f"Compare incoming and unfinished work against a 15-minute cook and equipment budget. Trigger above {self.policy['overload_pct']}%; recover at or below {self.policy['recovery_pct']}% across {self.policy['checks']} checks.")

    def uid(self):
        self.next_id += 1
        return self.next_id

    def cooks(self):
        recommended = self.plan['lunch_cooks'] if self.minute < self.dinner_hour*60 else self.plan['dinner_cooks']
        return (self.config['cooks'] or recommended) if self.minute >= self.dinner_hour*60 else recommended

    def workers(self):
        count = self.cooks()
        if self.indian:
            roles = [('Curry chef', {'curry', 'prep'}), ('Appetizer chef', {'appetizer', 'prep'})]
            if count == 2:
                roles[1][1].add('tandoor')
            else:
                roles.append(('Tandoor chef', {'tandoor'}))
            roles.extend((f'Relief cook {i+1}', {'curry', 'appetizer', 'tandoor', 'prep'})
                         for i in range(max(0, count-3)))
            roles.extend([('Packer / runner', {'packing', 'expo'}), ('Server', {'expo'})])
            if self.minute >= 17*60:
                roles.extend([('Evening helper', {'prep', 'expo'}), ('Evening server / runner', {'expo'})])
            return [{'name': name, 'skills': skills, 'remaining': 1.0} for name, skills in roles]
        return [{'name': name, 'skills': skills, 'remaining': 1.0}
                for name, skills in american.roster(self.minute, count)]

    def new_task(self, station, elapsed, hands, ticket_id=None, dish_id=None, dependencies=None, component=None):
        if isinstance(elapsed, tuple):
            elapsed = self.rng.uniform(*elapsed)
        continuous = hands == 'continuous'
        if continuous:
            hands = elapsed
        attended = continuous and self.indian
        if attended:
            # The estimated attention budget covers the whole finishing step.
            # Do not add undocumented exclusive setup/unload minutes on top.
            # Four pans can share a chef at the explicit 15-second assumption.
            ticks = max(1, math.ceil(elapsed))
            attention_schedule = [self.config.get('pan_attention', .25)]*ticks
            hands = sum(attention_schedule)
        scale = 1  # Scenario v1 uses documented recipe durations; demand and baskets vary.
        task = {'id': self.uid(), 'station': station, 'elapsed': elapsed*scale,
                'hands': hands*scale, 'ticket_id': ticket_id, 'dish_id': dish_id,
                'dependencies': dependencies or [], 'component': component, 'status': 'waiting',
                'created': self.minute, 'initial_hands': hands*scale, 'initial_elapsed': elapsed*scale}
        # Each tick owns an intervention budget. Passive work is distributed across
        # loading, checks and unloading; continuous work requires a cook every tick.
        ticks = max(1, math.ceil(elapsed))
        schedule = [0.0]*ticks
        priority = list(range(ticks)) if continuous or hands >= elapsed else list(dict.fromkeys(
            [0, ticks-1, ticks//2] + list(range(ticks))))
        remaining = hands
        for i in priority:
            amount = min(1.0, remaining)
            schedule[i] = amount
            remaining -= amount
        if remaining > 1e-8:
            schedule[-1] += remaining
        if attended:
            schedule = attention_schedule
        task.update(work_schedule=schedule, tick=0, continuous=continuous, attended=attended)
        self.tasks.append(task)
        return task

    def online_quote(self):
        if self.minute >= self.order_cutoff or self.ordering_paused:
            return None
        return {'basis': 'Order-specific production schedule', 'delivery_window': None,
                'delivery_minutes': None, 'prep_minutes': None, 'extra_minutes': 0,
                'ready_at': None}

    def estimate_open_tickets(self, rows=None):
        """Project accepted work through the existing scheduler with no future arrivals."""
        pending = [t for t in self.tickets if t['ready'] is None and t['channel'] != 'Dine-in']
        if not pending or self.fast:
            return
        if rows is None or any(rows[ticket['id']]['ready'] is None for ticket in pending):
            rows, _ = self.admission_projection(horizon=1440)
        for ticket in pending:
            ready = rows[ticket['id']]['ready']
            estimate = {'ready_at': clock(ready) if ready is not None else None,
                        'prep_minutes': ready-ticket['created'] if ready is not None else None,
                        'delivery_window': None, 'delivery_minutes': None,
                        'basis': 'Accepted tickets and seated commitments; future arrivals may change readiness'}
            if not ticket.get('quote') or ticket['quote']['ready_at'] is None:
                ticket['quote'] = estimate
            ticket['current_estimate'] = estimate

    def indian_offer(self, channel, size):
        choices = [r for r in CATALOG if r['quantity'] > 0 and (channel != 'Dine-in' or r['is_entree'])]
        selected = self.offered_menu_rng.choices(choices, weights=[r['quantity'] for r in choices], k=size)
        names = [r['name'] for r in selected for _ in range(r['portions'])]
        self.offered_menu_counts.update(names)
        return {'names': names, 'seed': self.offered_menu_rng.getrandbits(32)}

    def add_ticket(self, channel, size, party=None, menu_choices=None, origin=None, classification=None, offer=None):
        if origin is None:
            origin, classification = origin_for(self.origin_rng, self.config['service_date'], min(20, max(10, self.minute//60)), channel) if self.indian else (self.rng.choice(PLATFORM_NAMES) if channel == 'Delivery' else 'Direct online' if channel == 'Pickup' else 'In-store', 'scenario assumption')
        ticket = {'id': self.uid(), 'channel': channel, 'origin': origin, 'classification': classification,
                  'provider': origin if origin in PLATFORM_NAMES else None,
                  'created': self.minute, 'dishes': [], 'ready': None}
        if channel != 'Dine-in':
            ticket['quote'] = self.online_quote()
        self.tickets.append(ticket)
        self.arrivals[channel] += 1
        if self.indian:
            previous_rng = self.rng
            if offer is not None:
                self.rng = random.Random(offer['seed'])
            try:
                self.add_indian_dishes(ticket, size, menu_choices, offer)
            finally:
                self.rng = previous_rng
            if party is not None:
                party['ticket_id'] = ticket['id']
            self.set_service_limit(ticket)
            return ticket
        choices = menu_choices if menu_choices is not None else american.offered_menu(self.menu_rng, channel, size)
        recipes = [MENUS[self.config['cuisine']][choice] for choice in choices]
        food_before_fries = []
        fries_assembly = []
        for name, operations, components in recipes:
            dish = {'id': self.uid(), 'ticket_id': ticket['id'], 'name': name,
                    'components': components, 'reserved': False, 'done': False, 'tasks': []}
            self.dishes.append(dish)
            ticket['dishes'].append(dish)
            recipe = american.BY_NAME.get(name, {})
            batches = recipe.get('batches', 1)
            dish['components'] = [c for c in components if c != american.FRIES] * (
                recipe.get('pieces', 6)//6 if recipe.get('family') == 'Wings' else batches)
            ends = []
            for batch_index in range(batches):
                dependencies = []
                for station, elapsed, hands in operations:
                    if recipe.get('family') == 'Wings' and station == 'Sauce / finish':
                        portions = min(american.WING_PIECES_PER_BASKET, recipe['pieces'] - batch_index*american.WING_PIECES_PER_BASKET)/6
                        elapsed, hands = elapsed*portions, hands*portions
                    task = self.new_task(station, elapsed, hands, ticket['id'], dish['id'],
                                         dependencies if recipe.get('family') == 'Wings' else [])
                    if recipe.get('family') == 'Wings' and station == 'Fry':
                        task['wing_kind'] = name.split(' wings')[0]
                        task['wing_pieces'] = min(american.WING_PIECES_PER_BASKET,
                                                  recipe['pieces'] - batch_index*american.WING_PIECES_PER_BASKET)
                    dish['tasks'].append(task)
                    dependencies = [task['id']]
                    if recipe.get('family') != 'Wings':
                        ends.append(task['id'])
                if recipe.get('family') == 'Wings':
                    ends.extend(dependencies)
            expo = self.new_task('Expo', 1, recipe.get('assembly_hands', .6), ticket['id'], dish['id'], ends)
            dish['tasks'].append(expo)
            if american.FRIES in components:
                expo['ingredients'] = {american.FRIES: 1}
                fries_assembly.append(expo)
                food_before_fries.extend(ends)
            else:
                food_before_fries.append(expo['id'])
        for expo in fries_assembly:
            # Portion the fries once the other food on the order is ready.
            expo['dependencies'] = food_before_fries[:]
        finished = [d['tasks'][-1]['id'] for d in ticket['dishes']]
        station = 'Expo' if channel == 'Dine-in' else 'Packing'
        duration = 2 if channel == 'Dine-in' else PACKING_HANDOFF_MINUTES
        ticket['finish_task'] = self.new_task(station, duration, duration, ticket['id'], dependencies=finished)
        if party is not None:
            party['ticket_id'] = ticket['id']
        self.set_service_limit(ticket)
        return ticket

    def add_indian_dishes(self, ticket, size, menu_choices, offer=None):
        menu = MENUS[INDIAN]
        dine_in = ticket['channel'] == 'Dine-in'
        if offer is not None:
            recipes = [(name, BY_NAME[name]['steps'], BY_NAME[name]['components']) for name in offer['names']]
        elif menu_choices is not None:
            selected = [BY_NAME[choice if isinstance(choice, str) else menu[choice][0]] for choice in menu_choices]
            recipes = [(r['name'], r['steps'], r['components']) for r in selected for _ in range(r['portions'])]
        else:
            candidates = [r for r in CATALOG if r['quantity'] > 0 and (not dine_in or r['is_entree'])]
            selected = self.menu_rng.choices(candidates, weights=[r['quantity'] for r in candidates], k=size)
            recipes = [(r['name'], r['steps'], r['components']) for r in selected for _ in range(r['portions'])]
        if dine_in:
            included_breads = sum(BY_NAME.get(name, {}).get('family') == 'Combinations' for name, _, _ in recipes)
            recipes += [INCLUDED_NAAN]*max(0, size-included_breads)
        finished = []
        plating_dependencies = []
        dishes_to_plate = 0
        rice = Counter()
        for name, operations, components in recipes:
            dish = {'id': self.uid(), 'ticket_id': ticket['id'], 'name': name, 'components': components,
                    'reserved': True, 'done': False, 'tasks': []}
            ticket['dishes'].append(dish)
            self.dishes.append(dish)
            recipe = BY_NAME[name]
            is_naan = recipe['family'] == 'Combinations' or 'naan' in name.lower()
            graph = recipe['step_dependencies']
            for index, (station, elapsed, hands) in enumerate(operations):
                dependencies = [dish['tasks'][i]['id'] for i in graph[index]]
                task = self.new_task(station, elapsed, hands, ticket['id'], dish['id'], dependencies)
                if is_naan and station in ('Naan bench', 'Bread finish'):
                    task['naan_batch'] = True
                if load := indian_appetizer_load(recipe, station):
                    task['indian_load'] = load
                dish['tasks'].append(task)

            already_handled = False
            if dine_in:
                plate_tasks = dish['tasks']
                if recipe['family'] == 'Combinations':
                    plate_tasks = [task for task in plate_tasks if task['station'] not in NAAN_STAGES]
                already_handled = (
                    all(task['station'] == 'Expo' for task in plate_tasks)
                    or (recipe['family'] == 'Breads' and plate_tasks[-1]['station'] == 'Bread finish')
                )
                if plate_tasks and not already_handled:
                    dishes_to_plate += 1
                    plating_dependencies.extend(task['id'] for task in plate_tasks)
            for component in components:
                if component == 'Rice':
                    if dine_in and already_handled:
                        consumer = dish['tasks'][-1]
                        ingredients = consumer.setdefault('ingredients', Counter())
                        ingredients[component] += 1
                    else:
                        rice[component] += 1
                    continue
                # Prepared sauce/protein is needed at finishing, not while raw
                # tikka cooks or the independent bread component is being made.
                consumer = next((t for t in dish['tasks'] if t['station'] == 'Curry burner'), dish['tasks'][0])
                ingredients = consumer.setdefault('ingredients', Counter())
                ingredients[component] += 1
            finished.extend(t['id'] for t in dish['tasks'])
        if dine_in:
            if not dishes_to_plate:
                return
            station = 'Expo'
            duration = INDIAN_PLATING_MINUTES_PER_DISH*dishes_to_plate
            dependencies = plating_dependencies
        else:
            station = 'Packing'
            duration = PACKING_HANDOFF_MINUTES if ticket['channel'] in ('Pickup', 'Delivery') else self.rng.uniform(2, 5)
            dependencies = finished
        ticket['finish_task'] = self.new_task(station, duration, duration, ticket['id'], dependencies=dependencies)
        ticket['finish_task']['ingredients'] = rice

    def unreserved_ingredients(self):
        if self.indian:
            needed = Counter()
            for task in self.tasks:
                if not task.get('ingredients_reserved') and (ingredients := task.get('ingredients')):
                    needed.update(ingredients)
            return needed
        return Counter(c for d in self.dishes if not d['reserved'] for c in d['components'])

    def set_service_limit(self, ticket):
        """User ranges, fixed at acceptance; interpolation is documented separately."""
        bounds = {'Dine-in': (45, 75), 'Delivery': (60, 90)}
        if ticket['channel'] not in bounds:
            return
        tasks = {t['id']: t for d in ticket['dishes'] for t in d['tasks']}
        finish = ticket.get('finish_task')
        if finish:
            tasks[finish['id']] = finish
        paths = {}
        def path(task_id):
            if task_id not in tasks:
                return 0
            if task_id not in paths:
                task = tasks[task_id]
                paths[task_id] = task['initial_elapsed'] + max((path(dep) for dep in task['dependencies']), default=0)
            return paths[task_id]
        preparation = max((path(task_id) for task_id in tasks), default=0)
        # Normalize against the longest recipe in this profile, not a guessed
        # customer deadline. Indian chains are sequential; American non-wing
        # dish operations can run concurrently.
        recipes = MENUS[self.config['cuisine']]
        duration = lambda value: max(value) if isinstance(value, (tuple, list)) else value
        longest = max((sum(duration(step[1]) for step in operations) if self.indian or 'wings' in name.lower()
                       else max((duration(step[1]) for step in operations), default=0))
                      for name, operations, _ in recipes)
        preparation_fraction = min(1, preparation / max(1, longest + (finish['initial_elapsed'] if finish else 0)))
        if ticket['channel'] == 'Dine-in':
            occupied = sum(table['party_id'] is not None for table in self.tables)
            busyness = occupied / max(1, len(self.tables))
            basis = dict(seated_tables=occupied, total_tables=len(self.tables))
        else:
            shares = self.plan['channel_shares']['Delivery']
            hour = min(self.profile['close_hour']-1, max(self.profile['open_hour'], ticket['created']//60))
            index = hour-self.profile['open_hour']
            if self.indian:
                rates = shares
                rate = rates[index]
            else:
                rates = american.demand_curves(self.weekday)['Delivery'][0]
                index = min(len(rates)-1, max(0, ticket['created']-self.profile['open_hour']*60))
                rate = rates[index]
            if self.config['scenario'] == 'dinner_rush' and 18*60 <= ticket['created'] < 18*60+30:
                rate *= 3
            busyness = min(1, rate / max(max(rates), 1e-9))
            basis = dict(demand_fraction_of_peak=round(busyness, 4))
        low, high = bounds[ticket['channel']]
        minutes = round(low + (high-low)*(busyness+preparation_fraction)/2)
        ticket.update(service_limit_minutes=minutes, service_limit_at=ticket['created']+minutes,
                      recovery_required=False,
                      service_limit_basis=dict(**basis, preparation_minutes=round(preparation, 2),
                                               preparation_fraction=round(preparation_fraction, 4)))

    def check_service_limits(self):
        for ticket in self.tickets:
            if (ticket['ready'] is None and 'service_limit_at' in ticket
                    and not ticket['recovery_required'] and self.minute > ticket['service_limit_at']):
                ticket['recovery_required'] = True
                self.recovery_counts[ticket['channel']] += 1
                self.note('SERVICE', 'Cancel / comp needed',
                          f"Ticket #{ticket['id']} exceeded its {ticket['service_limit_minutes']}-minute limit. Accepted work remains in production; no cancellation or comp has been issued.")

    def admission_projection(self, incoming=None, horizon=90, dispatch_rule=None, *, protect=None):
        """Forecast accepted work plus an optional concrete basket; no future arrivals.

        Copies never change live RNGs, inventory, tasks, clocks or platform state.
        Seated parties that have not ordered remain commitments in both forecasts.
        """
        # Retain the live work graph and completed direct dependencies, but do
        # not repeatedly copy the entire service history for every candidate.
        state = dict(self.__dict__)
        pending_tasks = [t for t in self.tasks if t['status'] != 'done']
        dependencies = {dep for t in pending_tasks for dep in t['dependencies']}
        state['tasks'] = [t for t in self.tasks if t['status'] != 'done' or t['id'] in dependencies]
        state['tickets'] = [t for t in self.tickets if t['ready'] is None]
        state['dishes'] = [d for d in self.dishes if not d['done']]
        for field in ('events', 'timeline', 'control_history', 'pending', 'pending_controls',
                      'worker_activity', 'completed_durations'):
            state[field] = []
        state['current'] = {}
        state['channel_durations'] = {channel: [] for channel in self.channel_durations}
        state['calibration'] = None
        state['config'] = {k: v for k, v in self.config.items() if k != '_calibration'}
        projection = object.__new__(type(self))
        # Production only reads these inputs. Each forecast has its own work and RNGs.
        memo = {id(state[field]): state[field] for field in ('plan', 'profile', 'specs', 'batch_specs', 'pars', 'policy')}
        memo.update((id(value), copy(value)) for value in state.values() if isinstance(value, random.Random))
        memo[id(self)] = projection
        projection.__dict__ = deepcopy(state, memo)
        projection.fast = True
        projection._admission_projection = True
        projection.external_platform_control = False
        if dispatch_rule is not None:
            projection.dispatch_rule = dispatch_rule
        candidate = deepcopy(incoming) if incoming else None
        scheduled = candidate.pop('ordered_at', None) if candidate else None
        table_id = candidate.pop('table_id', None) if candidate else None
        arrived_at = candidate.pop('arrived_at', self.minute) if candidate else self.minute
        candidate_party = None
        if scheduled is not None:
            candidate_party = dict(id=-1, size=candidate['size'], arrived=arrived_at, ordered_at=scheduled,
                                   ticket_id=None, leave_at=None,
                                   menu_choices=candidate.get('menu_choices'), offer=candidate.get('offer'))
            projection.parties.append(candidate_party)
            if table_id is not None:
                next(t for t in projection.tables if t['id'] == table_id)['party_id'] = -1
        added = projection.add_ticket(**candidate) if candidate and scheduled is None else None
        targets = {t['id']: t for t in projection.tickets if t['ready'] is None}
        seated = [p for p in projection.parties if p['ticket_id'] is None]
        limits = defaultdict(list)

        def watch(ticket, key):
            if key in protect:
                original = protect[key]
                if original['ready'] is None:
                    return
                deadline = max(original['ready'], original['deadline'])
            else:
                deadline = self.admission_deadline(ticket)
            limits[max(deadline, projection.minute + 1)].append((ticket, deadline))

        if protect is not None:
            for ticket in targets.values():
                watch(ticket, ticket['id'])
        # This is a production guard from the user's hour-and-a-half requirement,
        # not a new pickup cancellation rule. Forecasts beyond it cannot admit.
        end = projection.minute + horizon
        while projection.minute < end:
            if all(t['ready'] is not None for t in targets.values()) and not seated:
                break
            projection.minute += 1
            projection._release_departed_parties()
            for party in list(seated):
                if projection.minute >= party['ordered_at']:
                    saved_rng = projection.rng
                    projection.rng = random.Random(self.config['seed'] + party['id'])
                    try:
                        t = projection.add_ticket('Dine-in', party['size'], party,
                                                  menu_choices=party.get('menu_choices'), offer=party.get('offer'))
                    finally:
                        projection.rng = saved_rng
                    targets[t['id']] = t
                    t['admission_commitment'] = ('party', party['id'])
                    if protect is not None:
                        watch(t, t['admission_commitment'])
                    seated.remove(party)
            projection._produce()
            if limits and any(t['ready'] is None or t['ready'] > limit
                              for t, limit in limits.pop(projection.minute, ())):
                return None, None
        rows = {}
        for t in targets.values():
            key = t.get('admission_commitment', t['id'])
            rows[key] = dict(ready=t['ready'], deadline=self.admission_deadline(t))
        return rows, ('party', -1) if candidate_party else added['id'] if added else None

    @staticmethod
    def admission_deadline(ticket):
        return min(ticket.get('service_limit_at', ticket['created'] + 89), ticket['created'] + 89)

    @staticmethod
    def _compare_admission(baseline, projected, candidate_id):
        candidate = projected[candidate_id]
        if candidate['ready'] is None or candidate['ready'] > candidate['deadline']:
            return dict(accepted=False, reason='Incoming order would exceed its service limit',
                        ready_at=candidate['ready'], deadline=candidate['deadline'])
        if not Demo._protects_commitments(baseline, projected):
            return dict(accepted=False, reason='Incoming order would delay an accepted commitment past its limit',
                        ready_at=candidate['ready'], deadline=candidate['deadline'])
        return dict(accepted=True, reason='Incoming order and accepted commitments fit the schedule',
                    ready_at=candidate['ready'], deadline=candidate['deadline'])

    @staticmethod
    def _protects_commitments(baseline, projected):
        for key, before in baseline.items():
            after = projected[key]
            # An already-late order is not an excuse to close unrelated stations,
            # but new work must not make its projected completion any later.
            ceiling = before['deadline'] if before['ready'] is not None and before['ready'] <= before['deadline'] else before['ready']
            if after['ready'] is None or (ceiling is not None and after['ready'] > ceiling):
                return False
        return True

    def assess_admission(self, incoming, baseline=None, *, decision_only=False):
        if baseline is None:
            baseline, _ = self.admission_projection()
        projected, candidate_id = self.admission_projection(incoming, protect=baseline if decision_only else None)
        decision = (self._compare_admission(baseline, projected, candidate_id)
                    if projected is not None else {'accepted': False})
        if decision['accepted'] or not self.search_dispatch:
            return decision
        for rule in ('current', 'slack', 'ticket_slack'):
            if rule == self.dispatch_rule:
                continue
            projected, candidate_id = self.admission_projection(incoming, dispatch_rule=rule, protect=baseline)
            if projected is None:
                continue
            alternate = self._compare_admission(baseline, projected, candidate_id)
            if alternate['accepted']:
                return dict(alternate, dispatch_rule=rule)
        return decision

    def apply_dispatch(self, decision):
        if 'dispatch_rule' in decision:
            self.dispatch_rule = decision['dispatch_rule']
            self.note('ADMISSION', 'Kitchen work reordered',
                      'The order fits after changing task priority. Accepted commitments remain protected.')

    def reorder_for_clearance(self):
        """When intake ends, look for an earlier finish for the remaining tickets."""
        baseline, _ = self.admission_projection()
        if not baseline:
            return

        def score(schedule):
            finishes = [row['ready'] for row in schedule.values()]
            if any(ready is None for ready in finishes):
                return (math.inf, math.inf)
            return max(finishes), sum(finishes)

        best_score, best_rule = score(baseline), self.dispatch_rule
        for rule in ('current', 'slack', 'ticket_slack'):
            if rule == self.dispatch_rule:
                continue
            projected, _ = self.admission_projection(dispatch_rule=rule)
            if self._protects_commitments(baseline, projected) and score(projected) < best_score:
                best_score, best_rule = score(projected), rule
        if best_rule != self.dispatch_rule:
            self.dispatch_rule = best_rule
            self.note('ADMISSION', 'Kitchen work reordered',
                      'An alternate task order clears accepted tickets sooner after intake closes.')

    def delivery_admission_available(self, baseline=None):
        """Pause only when no distinct single-item menu route can fit.

        Single-item probes test whether any capacity remains; every actual basket
        still gets its own check. No future offered orders or RNG draws are used.
        """
        if baseline is None:
            baseline, _ = self.admission_projection()
        seen = set()
        for index, (name, operations, components) in enumerate(MENUS[self.config['cuisine']]):
            recipe = BY_NAME[name] if self.indian else american.BY_NAME[name]
            signature = repr((operations, components, recipe.get('step_dependencies'),
                              recipe.get('portions', 1), recipe.get('batches', 1), recipe.get('pieces'),
                              recipe.get('assembly_hands')))
            if self.indian:
                loads = tuple(load for station, _, _ in operations if (load := indian_appetizer_load(recipe, station)))
                if loads:
                    signature += repr(loads)
            if signature in seen:
                continue
            seen.add(signature)
            incoming = dict(channel='Delivery', size=1, menu_choices=[index],
                            origin='Admission forecast', classification='menu capacity probe')
            decision = self.assess_admission(incoming, baseline, decision_only=True)
            if decision['accepted']:
                return True
        return False

    def accepted_deadline_risk(self, commitments=None):
        """Use the admission forecast and only the user's limits, including seated commitments."""
        if commitments is None:
            commitments, _ = self.admission_projection()
        return any(row['ready'] is None or row['ready'] > row['deadline'] for row in commitments.values())

    def _seat_parties(self):
        if self.minute >= self.seating_cutoff:
            self.unseated += sum(p["size"] for p in self.waitlist)
            self.waitlist.clear()
            return
        baseline = None
        for party in list(self.waitlist):
            available = sorted((t for t in self.tables if t['party_id'] is None and t['seats'] >= party['size']),
                               key=lambda t: t['seats'])
            can_seat = bool(available)
            if can_seat:
                if 'ordering_delay' not in party:
                    party['ordering_delay'] = self.rng.randint(5, 12)
                    baseline = None
                ordered_at = self.minute + party['ordering_delay']
            if can_seat and self.schedule_admission:
                if baseline is None:
                    baseline, _ = self.admission_projection()
                decision = self.assess_admission(dict(channel='Dine-in', size=party['size'],
                    menu_choices=party.get('menu_choices'), offer=party.get('offer'),
                    ordered_at=ordered_at, table_id=available[0]['id'], arrived_at=party['arrived'],
                    origin='In-store', classification='seating reservation'), baseline, decision_only=True)
                can_seat = decision['accepted']
                if can_seat:
                    self.apply_dispatch(decision)
            if can_seat:
                table = available[0]
                table['party_id'] = party['id']
                party.update(table_id=table['id'], ordered_at=ordered_at, ticket_id=None,
                             leave_at=None, seated_at=self.minute)
                self.parties.append(party)
                baseline = None
                self.guests_seated_total += party['size']
                self.waitlist.remove(party)
            elif self.minute-party['arrived'] > 30:
                self.unseated += party['size']
                self.waitlist.remove(party)

    def _release_departed_parties(self):
        for party in list(self.parties):
            if party['leave_at'] is not None and self.minute >= party['leave_at']:
                table = next((t for t in self.tables if t['party_id'] == party['id']), None)
                if table is not None:
                    table['party_id'] = None
                self.parties.remove(party)

    def _minute(self):
        self.minute += 1
        hour = min(self.profile['close_hour']-1, self.minute//60)
        rush = self.config['scenario'] == 'dinner_rush' and 18*60 <= self.minute < 18*60+30
        multiplier = (2.0 if rush else 1.0)*self.config.get('_demand_scale', 1)
        minute_index = self.minute-self.profile['open_hour']*60
        party_rng = self.demand_rng
        parties = 0
        if self.minute < self.seating_cutoff:
            mean_party = toast_forecast(self.config['service_date'])['party_mean'] if self.indian else 2.91
            share = self.plan['channel_shares']['Dine-in'][hour-self.profile['open_hour']]
            dine_rate = share/60 if self.indian else american.demand_curves(self.weekday)['Dine-in'][0][minute_index]
            parties = sample_poisson(party_rng, self.plan['diners']*dine_rate/mean_party*multiplier)
        for _ in range(parties):
            sizes = toast_forecast(self.config['service_date'])['party_sizes'] if self.indian else dict(zip((1, 2, 3, 4, 5, 6), (.1, .40, .15, .24, .06, .05)))
            size = party_rng.choices(list(sizes), weights=list(sizes.values()))[0]
            self.guest_arrivals += size
            party = {'id': self.uid(), 'size': size, 'arrived': self.minute}
            if self.indian:
                party['offer'] = self.indian_offer('Dine-in', size)
            if not self.indian:
                party['menu_choices'] = american.offered_menu(self.offered_menu_rng, 'Dine-in', size)
                self.offered_menu_counts.update(american.CATALOG[i]['name'] for i in party['menu_choices'])
            self.waitlist.append(party)
        self._release_departed_parties()
        if self.minute < self.seating_cutoff:
            self._seat_parties()
        elif self.waitlist:
            self.unseated += sum(p['size'] for p in self.waitlist)
            self.waitlist.clear()
        for party in self.parties:
            if party['ticket_id'] is None and self.minute >= party['ordered_at']:
                self.add_ticket('Dine-in', party['size'], party, menu_choices=party.get('menu_choices'), offer=party.get('offer'))
        online_channels = (('pickup', 'Pickup'), ('delivery', 'Delivery'))
        if self.indian:
            online_channels += (('unknown', 'Unknown'),)
        for key, channel in online_channels if self.minute < self.order_cutoff else ():
            online_multiplier = (3.0 if rush else 1.0)*self.config.get('_demand_scale', 1)*self.config.get('_online_scale', 1)
            channel_share = self.plan['channel_shares'][channel][hour-self.profile['open_hour']]
            minute_rate = (channel_share/60 if self.indian else
                           american.demand_curves(self.weekday)[channel][0][minute_index])
            attempts = sample_poisson(self.demand_rng, self.plan[key]*minute_rate*online_multiplier)
            self.online_demand['attempted'] += attempts
            for _ in range(attempts):
                size = self.demand_rng.choices((2, 3, 4, 5, 6, 7, 8), (.10, .18, .24, .22, .14, .08, .04))[0] if self.indian else self.demand_rng.choices((1, 2, 3), (.4, .45, .15))[0]
                origin, classification = origin_for(self.origin_rng, self.config['service_date'], hour, channel) if self.indian else (self.origin_rng.choice(PLATFORM_NAMES) if channel == 'Delivery' else 'Direct online' if channel == 'Pickup' else 'In-store', 'scenario assumption')
                choices = None if self.indian else american.offered_menu(self.offered_menu_rng, channel, size)
                offer = self.indian_offer(channel, size) if self.indian else None
                if choices is not None:
                    self.offered_menu_counts.update(american.CATALOG[i]['name'] for i in choices)
                applied_state = self.platform_statuses().get(origin, {}).get('state', 'Accepting Orders')
                if (applied_state in ('Paused', 'Closed') if self.config.get('intervention') == 'auto' else
                        self.ordering_paused and channel != 'Unknown' and origin in PLATFORM_NAMES):
                    self.online_demand['unavailable'] += 1
                    if channel == 'Pickup' and origin not in PLATFORM_NAMES:
                        self.online_demand['direct_pickup_refused'] += 1
                    self.online_demand['provider_unavailable'] += 1
                else:
                    incoming = dict(channel=channel, size=size, origin=origin, classification=classification,
                                    menu_choices=choices, offer=offer)
                    if self.schedule_admission:
                        self.last_admission = self.assess_admission(incoming)
                        if not self.last_admission['accepted']:
                            self.online_demand['unavailable'] += 1
                            self.online_demand['schedule_declined'] += 1
                            if channel == 'Pickup' and origin not in PLATFORM_NAMES:
                                self.online_demand['direct_pickup_refused'] += 1
                            self.admission_refusals[self.last_admission['reason']] += 1
                            self.note('ADMISSION', 'Order not accepted', self.last_admission['reason'], self.last_admission)
                            continue
                        self.apply_dispatch(self.last_admission)
                    self.online_demand['accepted'] += 1
                    self.online_demand['accepted_busy' if applied_state == 'Busy Mode' else 'accepted_normal'] += 1
                    self.add_ticket(channel, size, origin=origin, classification=classification, menu_choices=choices, offer=offer)
        self._produce()

    def _share_naan_handling(self, leader, ordered_tasks, task_by_id):
        """Group already-ready naan at the bench or finishing station."""
        members = []
        capacity = self.specs['Tandoor wall']['slots']
        for task in ordered_tasks:
            if len(members) + 1 == capacity:
                break
            if (task is leader or task['status'] != 'waiting' or not task.get('naan_batch')
                    or task['station'] != leader['station']):
                continue
            if any(task_by_id[dep]['status'] != 'done' or task_by_id[dep]['finished_at'] == self.minute
                   for dep in task['dependencies']):
                continue
            members.append(task['id'])
            task.update(status='batched', batch_leader=leader['id'], started_at=self.minute,
                        elapsed=0, initial_elapsed=0, hands=0, initial_hands=0)
        if members:
            leader['batch_members'] = members

    def _share_wing_basket(self, leader, ordered_tasks, dish_by_id):
        """Combine only already-waiting compatible raw wings at basket loading.

        No extra batching wait, cooked stock, or addition to an active basket.
        Keep every portion's handling labor and independent sauce/finish tasks.
        Followers retain dependency IDs; only equipment occupancy is shared.
        """
        if not leader.get('wing_kind'):
            return
        pieces = leader['wing_pieces']
        followers = []
        for task in ordered_tasks:
            if (task is leader or task['status'] != 'waiting'
                    or task.get('wing_kind') != leader['wing_kind']
                    or task['initial_elapsed'] != leader['initial_elapsed']
                    or not dish_by_id[task['dish_id']]['reserved']
                    or pieces + task['wing_pieces'] > american.WING_PIECES_PER_BASKET):
                continue
            pieces += task['wing_pieces']
            followers.append(task)
        if not followers:
            return
        leader['batch_pieces'] = pieces
        self._combine_cooking_load(leader, followers)

    def _share_indian_cooking_load(self, leader, ordered_tasks, task_by_id):
        load = leader['indian_load']
        _, _, limit = load
        followers = []
        for task in ordered_tasks:
            if len(followers) + 1 >= limit:
                break
            if task is leader or task['status'] != 'waiting' or task.get('indian_load') != load:
                continue
            if any(task_by_id[dep]['status'] != 'done' or task_by_id[dep]['finished_at'] == self.minute
                   for dep in task['dependencies']):
                continue
            followers.append(task)
        if followers:
            # Keep the slowest cooking cycle and enough equipment time for all
            # of the original handling, under the chef's one-minute budget.
            elapsed = max(leader['elapsed'], *(task['elapsed'] for task in followers),
                          leader['hands'] + sum(task['hands'] for task in followers))
            leader['elapsed'] = leader['initial_elapsed'] = elapsed
            self._combine_cooking_load(leader, followers)
            for task in followers:
                task['started_at'] = self.minute

    @staticmethod
    def _combine_cooking_load(leader, followers):
        leader['batch_members'] = [t['id'] for t in followers]
        # Preserve arrival-time labor attribution when the shared cook task
        # takes over handling from a more recently created order.
        leader['arrival_hands'] = leader['initial_hands']
        for task in followers:
            task['arrival_hands'] = task['initial_hands']
            leader['hands'] += task['hands']
            leader['initial_hands'] += task['initial_hands']
            task.update(status='batched', batch_leader=leader['id'], elapsed=0,
                        initial_elapsed=0, hands=0, initial_hands=0)
        ticks = math.ceil(leader['elapsed'])
        priority = list(dict.fromkeys([0, ticks-1, ticks//2] + list(range(ticks))))
        schedule = [0.0]*ticks
        remaining = leader['hands']
        for i in priority:
            schedule[i] = min(1.0, remaining)
            remaining -= schedule[i]
        assert remaining <= 1e-8, 'Handling must fit the shared cook cycle'
        leader['work_schedule'] = schedule

    def _dispatch_priority(self, tasks):
        """Rank waiting work using ticket deadlines and remaining dependencies."""
        paths = {}
        ticket_work = Counter()
        for task in reversed(tasks):
            if task['status'] == 'done':
                continue
            task_id = task['id']
            path = math.ceil(task['elapsed']) + paths.get(task_id, 0)
            paths[task_id] = path
            ticket_work[task['ticket_id']] += task['hands']
            for dep in task['dependencies']:
                paths[dep] = max(paths.get(dep, 0), path)

        deadlines = {t['id']: min(t.get('service_limit_at', t['created']+89), t['created']+89)
                     for t in self.tickets if t['ready'] is None}
        tickets = {t['id']: t for t in self.tickets if t['ready'] is None}

        def priority(task):
            ticket_id = task['ticket_id']
            path = paths.get(task['id'], 0)
            # Keep bulk prep in its original age order relative to work with
            # no ticket. Scarce prep labor is still assigned by _produce.
            deadline = deadlines.get(ticket_id, task['created']+89)
            if self.dispatch_rule == 'ticket_slack':
                slack = min(deadline-self.minute-path,
                            deadline-self.minute-ticket_work[ticket_id])
                return task['status'] != 'active', slack, ticket_work[ticket_id], -path, task['id']
            return task['status'] != 'active', deadline-self.minute-path, tickets.get(ticket_id, task)['created'], task['id']

        return sorted(tasks, key=priority)

    def expected_curry_tikka(self):
        """Forecast portions before intake closes using the plan's hourly demand."""
        lookahead = 120 if 15*60 <= self.minute < 17*60 else 60
        end = min(self.order_cutoff, self.minute + lookahead)
        expected = 0
        for hour in range(self.minute//60, (end-1)//60+1):
            index = hour - self.profile['open_hour']
            minutes = min(end, (hour+1)*60) - max(self.minute, hour*60)
            items = sum(self.plan[key]*self.plan['channel_shares'][channel][index]*per_arrival
                        for key, channel, per_arrival in (('diners', 'Dine-in', 1), ('pickup', 'Pickup', 4.56),
                                                          ('delivery', 'Delivery', 4.56), ('unknown', 'Unknown', 4.56)))
            expected += minutes*items/60
        return math.ceil(expected*self.tikka_share)

    def _schedule_american_fries(self, task_by_id, dish_by_id):
        """Keep finite hot stock for tickets nearing handoff."""
        while self.held_fries and self.held_fries[0][0] <= self.minute:
            _, portions = self.held_fries.popleft()
            self.stock[american.FRIES] -= portions
        batch = american.FRIES_BATCH
        needed = 0
        cooking = 0
        for task in self.tasks:
            if task['status'] == 'done':
                continue
            if task['component'] == american.FRIES:
                cooking += task['batch_yield']
            elif (task['status'] == 'waiting' and (portions := task.get('ingredients', {}).get(american.FRIES))
                  and dish_by_id[task['dish_id']]['reserved']):
                if all(dep['status'] == 'done' or (dep['status'] == 'active' and dep['elapsed'] <= batch['elapsed'])
                       for dep in (task_by_id[dependency] for dependency in task['dependencies'])):
                    needed += portions
        shortage = max(0, needed - self.stock[american.FRIES] - cooking)
        for _ in range(math.ceil(shortage / batch['yield'])):
            task = self.new_task('Fry', batch['elapsed'], batch['hands'], component=american.FRIES)
            task['batch_yield'] = batch['yield']
            task_by_id[task['id']] = task

    def _reserve_task_ingredients(self, task):
        ingredients = task.get('ingredients', {})
        if any(self.stock[c] < count for c, count in ingredients.items()):
            return False
        for component, count in ingredients.items():
            self.stock[component] -= count
            if component == american.FRIES:
                while count:
                    used = min(count, self.held_fries[0][1])
                    self.held_fries[0][1] -= used
                    count -= used
                    if not self.held_fries[0][1]:
                        self.held_fries.popleft()
        task['ingredients_reserved'] = True
        return True

    def _produce(self):
        self.check_service_limits()
        for dish in self.dishes:
            if dish['done'] or dish['reserved']:
                continue
            if all(self.stock[c] >= count for c, count in Counter(dish['components']).items()):
                for component in dish['components']:
                    self.stock[component] -= 1
                dish['reserved'] = True
        ingredients_needed = self.unreserved_ingredients()
        draining = self.indian and self.minute >= self.order_cutoff
        if draining:
            # Queued replenishment has no ticket dependency until a portion is
            # reserved. Drop unused pending batches once intake has stopped.
            self.tasks[:] = [task for task in self.tasks if not (
                task['status'] == 'waiting' and task['component']
                and self.stock[task['component']] >= ingredients_needed[task['component']])]
        for component, stock in self.stock.items():
            if component == american.FRIES:
                continue
            batch = self.batch_specs.get(component)
            target = self.pars[component] if 15*60 <= self.minute < 17*60 else 25
            if batch:
                afternoon_prep = not self.indian and self.has_forecast_demand and 15*60 <= self.minute < 18*60
                target = self.pars[component] if self.preparing or afternoon_prep else 0
                target = max(target, ingredients_needed[component])
                if component == CURRY_TIKKA and not self.preparing and self.minute < self.order_cutoff:
                    target += self.expected_curry_tikka() + batch['yield']
            if draining or self.minute >= self.close_minute or (self.indian and not self.has_forecast_demand):
                target = ingredients_needed[component]
            if stock < target and not any(t['component'] == component and t['status'] != 'done' for t in self.tasks):
                elapsed = 25 if 'Rice' in component else (30 if 'base' in component or 'sauce' in component else 15)
                hands = 6 if 'Rice' in component else 12
                station = 'Stock pot' if self.indian else 'Prep'
                if batch:
                    elapsed, hands = batch['elapsed'], batch['hands']
                    station = batch.get('station', station)
                task = self.new_task(station, elapsed, hands, component=component)
                if batch and 'positions' in batch:
                    task['positions'] = batch['positions']
                task['batch_yield'] = batch['yield'] if batch else 40
        # Include newly created replenishment tasks.
        task_by_id = {task['id']: task for task in self.tasks}
        dish_by_id = {dish['id']: dish for dish in self.dishes}
        if not self.indian:
            self._schedule_american_fries(task_by_id, dish_by_id)
        workers = self.workers()
        # Each dedicated packer has one bench. Spare workers cannot give a
        # single bench more than one minute of packing time per tick.
        packers = [worker for worker in workers if 'packing' in worker['skills']][:self.specs['Packing']['slots']]
        assignments = {w['name']: [] for w in workers}
        active = Counter()
        for task in self.tasks:
            if task['status'] == 'active':
                active[task['station']] += task.get('positions', 1)
        appetizer_busy = self.indian and any(
            self.specs[t['station']]['group'] == 'appetizer' and not t.get('borrowed') and t['status'] != 'done'
            for t in self.tasks)
        ordered_tasks = self.tasks
        if self.indian and self.dispatch_rule != 'current':
            ordered_tasks = self._dispatch_priority(self.tasks)
        elif self.indian:
            # Protect active cooking. For waiting work, subtract its remaining
            # cooking chain from arrival time so long raw cooking starts ahead
            # of quick sides; arrival time still ages every waiting task.
            # This uses recipe durations, not an invented service deadline.
            remaining_path = {}
            for dish in self.dishes:
                successors = {t['id']: [] for t in dish['tasks']}
                for task in dish['tasks']:
                    for dep in task['dependencies']:
                        successors[dep].append(task['id'])
                for task in reversed(dish['tasks']):
                    remaining_path[task['id']] = max(0, task['elapsed']) + max(
                        (remaining_path[child] for child in successors[task['id']]), default=0)
            limits = {t['id']: t['service_limit_at'] for t in self.tickets if 'service_limit_at' in t}
            ordered_tasks = sorted(self.tasks, key=lambda t: (
                t['status'] != 'active',
                limits.get(t['ticket_id'], float('inf')) > self.minute + remaining_path.get(t['id'], 0),
                t['created'] - (remaining_path.get(t['id'], 0) if t['status'] == 'waiting' else 0),
                t['created'], t['id']))
        if not self.indian:
            deadlines = {t['id']: min(t.get('service_limit_at', t['created']+89), t['created']+89) for t in self.tickets}
            ordered_tasks = sorted(self.tasks, key=lambda t: (t['status'] != 'active',
                                   deadlines.get(t['ticket_id'], self.minute), t['created'], t['id']))
        for task in ordered_tasks:
            if task['status'] in ('done', 'batched'):
                continue
            if task['dish_id'] and not dish_by_id[task['dish_id']]['reserved']:
                continue
            if any(task_by_id[dep]['status'] != 'done' or
                   task_by_id[dep]['finished_at'] == self.minute for dep in task['dependencies']):
                continue
            station = task['station']
            if (station == 'Curry burner' and task['status'] == 'waiting'
                    and active[station] >= self.specs[station]['slots'] and not active['Appetizer burner']
                    and not appetizer_busy):
                station = 'Appetizer burner'
            group = 'prep' if station == 'Prep' else self.specs[task['station']]['group']
            slots = 1 if station == 'Prep' else self.specs[station]['slots']
            if task.get('borrowed'):
                group = 'curry'
            positions = task.get('positions', 1)
            minimum_remaining = 1e-8 if station == 'Packing' else 0
            station_workers = packers if station == 'Packing' else workers
            eligible_workers = [w for w in station_workers if group in w['skills'] and w['remaining'] > minimum_remaining]
            if self.indian and group == 'prep':
                # Preserve scarce station chefs when the scheduled helper can
                # do bulk prep. Otherwise use the chef with less line work.
                def other_work(worker):
                    return sum(t['hands'] for t in self.tasks if t['status'] != 'done'
                               and self.specs[t['station']]['group'] != 'prep'
                               and self.specs[t['station']]['group'] in worker['skills'])
                eligible_workers.sort(key=other_work)
            if not self.indian:
                # Use specialists first so hot/prep work does not consume the
                # only cooks able to finish, assemble and hand off dishes.
                eligible_workers.sort(key=lambda w: len(w['skills']))
            if task['status'] == 'waiting':
                if self.indian and not self.config.get('_tandoor_overlap', True):
                    other = {'Tandoor': 'Tandoor wall', 'Tandoor wall': 'Tandoor'}.get(station)
                    if other and active[other]:
                        continue
                if active[station] + positions > slots or (task['hands'] > 0 and not eligible_workers):
                    continue
                if (self.indian or task.get('ingredients')) and not task.get('ingredients_reserved'):
                    if not self._reserve_task_ingredients(task):
                        continue
                if task.get('naan_batch'):
                    self._share_naan_handling(task, ordered_tasks, task_by_id)
                if task.get('indian_load'):
                    self._share_indian_cooking_load(task, ordered_tasks, task_by_id)
                if not self.indian:
                    self._share_wing_basket(task, ordered_tasks, dish_by_id)
                task['status'] = 'active'
                task['started_at'] = self.minute
                if station != task['station']:
                    task['borrowed'] = True
                    task['station'] = station
                active[station] += positions
            # Required interventions cannot be paid early. A continuous-stirring step
            # cannot advance without labor, and unloading retains the equipment slot.
            due = task['work_schedule'][task['tick']]
            hands_budget = min(1, due)
            spent = 0
            for worker in eligible_workers:
                amount = min(hands_budget, worker['remaining'])
                hands_budget -= amount
                task['hands'] -= amount
                worker['remaining'] -= amount
                if amount > 0:
                    assignments[worker['name']].append({'task_id': task['id'], 'dish': dish_by_id.get(task['dish_id'], {}).get('name') or task['component'] or station, 'station': station, 'minutes': amount})
                spent += amount
                if hands_budget <= 1e-8:
                    break
            task['work_schedule'][task['tick']] = max(0, due-spent)
            if due-spent <= 1e-8:
                task['elapsed'] = max(0, task['elapsed']-1)
                task['tick'] = min(len(task['work_schedule'])-1, task['tick']+1)
            if task['hands'] <= 1e-8 and task['elapsed'] <= 0:
                task['status'] = 'done'
                task['finished_at'] = self.minute
                if station == 'Packing':
                    active[station] -= positions
                for member in task.get('batch_members', []):
                    task_by_id[member].update(status='done', finished_at=self.minute)
                if task['component']:
                    component = task['component']
                    portions = task.get('batch_yield', 40)
                    self.stock[component] += portions
                    self.prep_batches[component] += 1
                    if component == american.FRIES:
                        expires = self.minute + american.FRIES_BATCH['hold_minutes']
                        self.held_fries.append([expires, portions])
        self.worker_activity = [{'role': w['name'], 'assignments': assignments[w['name']], 'minutes_used': round(1-w['remaining'], 4)} for w in workers]
        for dish in self.dishes:
            if not dish['done'] and all(t['status'] == 'done' for t in dish['tasks']):
                dish['done'] = True
                self.completed_dishes += 1
        for ticket in self.tickets:
            if ticket['ready'] is None and all(d['done'] for d in ticket['dishes']) and (
                    'finish_task' not in ticket or ticket['finish_task']['status'] == 'done'):
                ticket['ready'] = self.minute
                self.last_ticket_ready = self.minute
                self.served_tickets += 1
                if 'service_limit_at' in ticket and not ticket['recovery_required']:
                    self.completed_before_limit[ticket['channel']] += 1
                self.completed_durations.append(self.minute-ticket['created'])
                self.channel_durations[ticket['channel']].append(self.minute-ticket['created'])
                party = next((p for p in self.parties if p['ticket_id'] == ticket['id']), None)
                if party:
                    if self.indian:
                        party['leave_at'] = max(party['arrived']+90, self.minute+20)
                    else:
                        party['leave_at'] = self.minute+self.rng.randint(30, 50)
        if self.fast and self.minute % 5 == 0:
            retired = {t['id'] for t in self.tasks if t['status'] == 'done' and t['created'] < self.minute-CAPACITY_WINDOW}
            if retired:
                for t in self.tasks:
                    t['dependencies'] = [d for d in t['dependencies'] if d not in retired]
                self.tasks = [t for t in self.tasks if t['id'] not in retired]
            self.tickets = [t for t in self.tickets if t['ready'] is None]
            self.dishes = [d for d in self.dishes if not d['done']]

    def capacity_signal(self):
        window = CAPACITY_WINDOW
        workers = self.workers()
        recent = [t for t in self.tasks if self.minute-window < t['created'] <= self.minute]
        unfinished = [t for t in self.tasks if t['status'] != 'done']
        rows = []
        for name, spec in self.specs.items():
            incoming = sum(t['initial_elapsed']*t.get('positions', 1) for t in recent if t['station'] == name)
            pending = sum(t['elapsed']*t.get('positions', 1) for t in unfinished if t['station'] == name)
            capacity = spec['slots']*window
            rows.append((name+' equipment', incoming/capacity, pending/capacity))
        # Whole-team and skill-pool constraints prevent treating shared cooks as independent station staff.
        groups = [('Cook team', None), ('Hot line cooks', 'hot'), ('Cold / expo cooks', 'cold'), ('Preparation', 'prep'), ('Packing staff', 'packing')]
        if self.indian:
            groups = [('Service team', None)] + [(group.capitalize()+' staff', group)
                                                   for group in dict.fromkeys(s['group'] for s in self.specs.values())]
        for label, group in groups:
            def matches(task):
                task_group = 'prep' if task['station'] == 'Prep' else self.specs[task['station']]['group']
                return group is None or ('curry' if task.get('borrowed') else task_group) == group
            count = len(workers) if group is None else sum(group in w['skills'] for w in workers)
            budget = max(1, count)*window
            rows.append((label, sum(t.get('arrival_hands', t['initial_hands']) for t in recent if matches(t))/budget,
                         sum(t['hands'] for t in unfinished if matches(t))/budget))
        worst = max(rows, key=lambda row: max(row[1], row[2]))
        return {'window_minutes': window, 'incoming_pct': round(max(r[1] for r in rows)*100, 1),
                'backlog_pct': round(max(r[2] for r in rows)*100, 1),
                'pressure_pct': round(max(worst[1], worst[2])*100, 1), 'bottleneck': worst[0],
                'explanation': 'Comparing incoming and unfinished work with staffed cook and equipment capacity.'}

    def kitchen_snapshot(self):
        stations = []
        all_workers = self.workers()
        for name, spec in self.specs.items():
            tasks = [t for t in self.tasks if t['station'] == name and t['status'] != 'done']
            hands = sum(t['hands'] for t in tasks)
            compatible = sum(spec['group'] in worker['skills'] for worker in all_workers)
            # Approximate clearance; accounts for shared cook time and finite equipment, not a ready-time promise.
            clearance = max(hands/max(1, compatible), sum(t['elapsed']*t.get('positions', 1) for t in tasks)/spec['slots'])
            stations.append({'name': name, 'waiting': sum(t['status'] == 'waiting' for t in tasks),
                             'cooking': sum(t.get('positions', 1) for t in tasks if t['status'] == 'active'), 'slots': spec['slots'],
                             'work_minutes': round(hands, 1), 'clearance_minutes': round(clearance, 1)})
        hot_hands = sum(t['hands'] for t in self.tasks if t['status'] != 'done' and
                        t['station'] != 'Prep' and self.specs[t['station']]['group'] == 'hot')
        # Shared workers must not be counted independently at each hot station.
        shared_clearance = hot_hands / max(1, sum('hot' in worker['skills'] for worker in all_workers))
        all_hands = sum(t['hands'] for t in self.tasks if t['status'] != 'done')
        total_clearance = all_hands/max(1, len(all_workers))
        clearance = max([s['clearance_minutes'] for s in stations]+[shared_clearance, total_clearance])
        open_tickets = [t for t in self.tickets if t['ready'] is None]
        tables = []
        for table in self.tables:
            party = next((p for p in self.parties if p['id'] == table['party_id']), None)
            state = 'Available' if party is None else ('Ordering' if party['ticket_id'] is None else ('Dining' if party['leave_at'] is not None else 'In kitchen'))
            tables.append({'id': table['id'], 'seats': table['seats'], 'guests': party['size'] if party else 0,
                           'state': state, 'ticket_id': party['ticket_id'] if party else None})
        return {'time': clock(self.minute), 'minute': self.minute, 'cooks': self.cooks(),
                'prep_cook': any(w['name'] == 'Prep cook' for w in all_workers),
                'occupied_seats': sum(p['size'] for p in self.parties),
                'occupied_tables': len(self.parties), 'tables': len(self.tables), 'table_map': tables,
                'guests_seated_today': self.guests_seated_total,
                'open_delivery': sum(t['channel'] == 'Delivery' for t in open_tickets),
                'open_pickup': sum(t['channel'] == 'Pickup' for t in open_tickets),
                'open_dine_in': sum(t['channel'] == 'Dine-in' for t in open_tickets),
                'open_unknown': sum(t['channel'] == 'Unknown' for t in open_tickets),
                'origin_workload': [{'origin': origin, 'open_tickets': sum(t['origin'] == origin for t in open_tickets),
                                     'open_dishes': sum(not d['done'] for t in open_tickets if t['origin'] == origin for d in t['dishes'])}
                                    for origin in sorted({t['origin'] for t in self.tickets})],
                'waiting_guests': sum(p['size'] for p in self.waitlist),
                'service_admission': {
                    'pickup_state': 'Closed' if self.minute >= self.order_cutoff else 'Accepting Orders',
                    'seating_state': 'Closed' if self.minute >= self.seating_cutoff else 'Holding new parties' if self.schedule_admission and self.waitlist else 'Seating parties',
                    'unseated_guests': self.unseated, 'guest_arrivals': self.guest_arrivals,
                    'walkouts': None,
                    'failed_dine_in_tickets': self.recovery_counts['Dine-in']},
                'open_tickets': len(open_tickets), 'open_dishes': sum(not d['done'] for d in self.dishes),
                'clearance_minutes': round(clearance, 1), 'stations': stations, 'worker_activity': self.worker_activity,
                'blocked_components': sorted(c for c, count in self.unreserved_ingredients().items()
                                             if count > self.stock[c]),
                'arrivals': dict(self.arrivals), 'completed_tickets': self.served_tickets,
                'admission_check': self.last_admission,
                'admission_refusals': dict(self.admission_refusals),
                'service_recovery': {'required': sum(self.recovery_counts.values()),
                    'by_channel': dict(self.recovery_counts),
                    'completed_before_limit': sum(self.completed_before_limit.values())},
                'unfinished_work': sum(t['elapsed'] for t in self.tasks if t['status'] != 'done' and t['station'] != 'Prep'),
                'capacity': self.capacity_signal(), 'service_metrics': self.service_metrics(),
                'tickets': [{'id': t['id'], 'channel': t['channel'], 'provider': t['provider'], 'origin': t['origin'], 'classification': t['classification'], 'age': self.minute-t['created'],
                             'service_limit_minutes': t.get('service_limit_minutes'),
                             'recovery_required': t.get('recovery_required', False),
                             'service_limit_basis': t.get('service_limit_basis'),
                             'items': [d['name'] for d in t['dishes']],
                             'remaining': sum(not d['done'] for d in t['dishes']),
                             'quote': t.get('quote'), 'current_estimate': t.get('current_estimate'), 'handoff': self.handoff_status(t)} for t in open_tickets],
                'components': [{'name': c, 'portions': n, 'batches': self.prep_batches[c],
                                'replenishing': any(t['component'] == c and t['status'] != 'done' for t in self.tasks)}
                               for c, n in sorted(self.stock.items())]}

    def service_metrics(self):
        rows = []
        channels = ('Dine-in', 'Pickup', 'Delivery', 'Unknown') if self.indian else ('Dine-in', 'Pickup', 'Delivery')
        for channel in channels:
            durations = self.channel_durations[channel]
            pending = [t for t in self.tickets if t['channel'] == channel and t['ready'] is None]
            rows.append(dict(channel=channel, completed=len(durations),
                             cancel_comp_required=self.recovery_counts[channel],
                             completed_within_limit=self.completed_before_limit[channel] if channel in ('Dine-in', 'Delivery') else None,
                             mean_minutes=round(sum(durations)/len(durations), 1) if durations else None,
                             max_minutes=max(durations) if durations else None,
                             open_tickets=len(pending),
                             open_over_limit=sum(t.get('recovery_required', False) for t in pending)))
        return rows

    @staticmethod
    def handoff_status(ticket):
        finish = ticket.get('finish_task')
        if finish is None or not all(d['done'] for d in ticket['dishes']):
            return None
        if finish['station'] == 'Packing':
            return 'Packing' if finish['status'] == 'active' else 'Waiting for packing'
        return 'Plating' if finish['status'] == 'active' else 'Waiting for plating'

    def note(self, kind, title, message, details=None):
        if self.fast:
            return
        self.events.append({'id': len(self.events)+1, 'time': clock(self.minute), 'kind': kind,
                            'title': title, 'message': message, 'details': details})

    def step(self, *, snapshot=True):
        if self.complete:
            return self.snapshot() if snapshot else None
        self.step_number += 1
        self.arrivals.clear()
        for _ in range(STEP_MINUTES):
            self._minute()
        if self.search_dispatch and self.minute == self.order_cutoff:
            self.reorder_for_clearance()
        self.current = self.kitchen_snapshot()
        capacity = self.current['capacity']
        previous_work = self.timeline[-1]['unfinished_work'] if self.timeline else self.previous_work
        growing = self.current['unfinished_work'] > previous_work + 1e-6
        commitments, _ = self.admission_projection()
        deadline_risk = self.accepted_deadline_risk(commitments)
        capacity['deadline_risk'] = deadline_risk
        capacity['thresholds'] = self.policy
        capacity['calibration_status'] = 'scheduler_admission' if self.schedule_admission else (self.calibration or {}).get('status', 'fixed_rule')
        # A late commitment remains a service failure, but does not establish
        # that recovered resources must stay closed to every new order.
        actionable_risk = deadline_risk and capacity['pressure_pct'] > self.policy['overload_pct']
        capacity['actionable_deadline_risk'] = actionable_risk
        overloaded_condition = capacity['pressure_pct'] > self.policy['overload_pct']
        recovered_condition = capacity['incoming_pct'] <= self.policy['recovery_pct'] and capacity['backlog_pct'] <= self.policy['recovery_pct'] and not growing
        self.growth_checks = self.growth_checks+1 if overloaded_condition else 0
        self.recovery_checks = self.recovery_checks+1 if recovered_condition else 0
        transition = None
        if not self.overloaded and self.growth_checks >= self.policy['checks']:
            self.overloaded = True
            self.recovery_checks = 0
            transition = 'OVERLOADED'
        elif self.overloaded and self.recovery_checks >= self.policy['checks']:
            self.overloaded = False
            self.growth_checks = 0
            transition = 'NORMAL'
        recovery_status = not growing if self.indian else recovered_condition
        self.current['status'] = ('RECOVERING' if recovery_status else 'OVERLOADED') if self.overloaded else ('WATCHING' if overloaded_condition else 'NORMAL')
        capacity['queue_growing'] = growing
        capacity['checks'] = self.growth_checks if not self.overloaded else self.recovery_checks
        capacity['explanation'] = (
            f"{capacity['bottleneck']} is the limiting resource. "
            + (f"Calibrated trigger: {self.policy['overload_pct']}%; recovery: {self.policy['recovery_pct']}%. " if self.calibration and self.calibration['status'] == 'calibrated' else '') +
            f"Incoming demand uses {capacity['incoming_pct']:g}% of the resource budget; "
            f"unfinished work uses {capacity['backlog_pct']:g}% of the next 15 minutes. "
            + ('Unfinished work is growing.' if growing else 'Unfinished work is steady or falling.')
            + (' Accepted orders are projected to miss their deadlines.' if deadline_risk else '')
            + (' Resource pressure remains above the control threshold; limit intake while the kitchen recovers.' if actionable_risk else '')
        )
        value = self.current['clearance_minutes']
        if transition:
            self.note('OBSERVE', 'Kitchen overwhelmed' if self.overloaded else 'Kitchen recovered',
                      capacity['explanation']+f" Confirmed across {self.policy['checks']} consecutive checks.")
            notification = {'notification_id': str(self.uid()), 'state': transition,
                            'observed_at': clock(self.minute), 'clearance_minutes': value,
                            'open_tickets': self.current['open_tickets'], 'cooks': self.cooks(),
                            'resource_pressure_pct': capacity['pressure_pct'],
                            'orders_by_origin': dict(Counter(t['origin'] for t in self.tickets if t['ready'] is None)),
                            'orders_by_service': dict(Counter(t['channel'] for t in self.tickets if t['ready'] is None))}
            self.pending.append({'payload': notification, 'remaining': list(PLATFORM_NAMES)})
            self.note('NOTIFY', 'Notify third-party platforms', 'Report the capacity change to the three local mock receivers.', notification)
        if self.minute < self.order_cutoff:
            previous = self.ordering_paused
            policy = self.config.get('intervention', 'pause')
            if policy == 'auto' and self.schedule_admission:
                self.ordering_paused = not self.delivery_admission_available(commitments)
                self.auto_growth_checks = 0
                self.pause_recovery_checks = 0
            elif policy == 'auto':
                pause_condition = capacity['pressure_pct'] > self.policy.get('pause_pct', self.policy['overload_pct'])
                if transition == 'OVERLOADED' or not self.overloaded:
                    self.auto_growth_checks = 0
                elif pause_condition:
                    self.auto_growth_checks += 1
                else:
                    self.auto_growth_checks = 0
                # Falling work is not spare capacity. Keep intake paused until
                # incoming and remaining work fit the staffed resource budget.
                self.pause_recovery_checks = (self.pause_recovery_checks+1
                                              if previous and recovered_condition else 0)
                if not self.overloaded:
                    self.ordering_paused = False
                    self.pause_recovery_checks = 0
                elif previous:
                    self.ordering_paused = self.pause_recovery_checks < PERSISTENCE_CHECKS
                    if not self.ordering_paused:
                        self.auto_growth_checks = 0
                else:
                    self.ordering_paused = self.auto_growth_checks >= self.policy.get('pause_checks', PERSISTENCE_CHECKS)
            else:
                self.ordering_paused = self.overloaded and policy == 'pause'
            if previous != self.ordering_paused:
                self.note('THROTTLE', 'Online availability updated',
                          'No menu order fits without missing a limit or harming an accepted commitment; pause online orders.' if self.ordering_paused and self.schedule_admission else 'Pause new online orders; finish accepted tickets.' if self.ordering_paused
                          else 'The schedule can fit menu orders again; resume intake with a check for each actual basket.' if self.schedule_admission else 'Resume online orders in Busy Mode after two checks without continuing overload.' if self.overloaded
                          else 'Resume online orders after confirmed recovery.')
        if self.config.get('intervention') == 'auto':
            target = ('Closed' if self.minute >= self.order_cutoff else 'Paused' if self.ordering_paused else
                      'Busy Mode' if self.overloaded else 'Accepting Orders')
            if target != self.control_target:
                self.control_target = target
                command = {'command_id': str(self.uid()), 'state': target,
                           'extra_minutes': max(5, 5*math.ceil(value/5)) if target == 'Busy Mode' else 0,
                           'issued_at': clock(self.minute)}
                self.pending_controls.append({'payload': command, 'remaining': list(PLATFORM_NAMES)})
                reason = 'Scheduled intake cutoff reached.' if target == 'Closed' else 'Kitchen state changed.'
                self.note('CONTROL', 'Set delivery apps to '+target, reason, command)
            if not self.external_platform_control:
                for command in self.pending_controls:
                    for provider in list(command['remaining']):
                        self.apply_platform_control(provider, command['payload'])
        self.estimate_open_tickets(commitments)
        self.current['tickets'] = self.kitchen_snapshot()['tickets']
        self.timeline.append({'time': clock(self.minute), 'minute': self.minute,
                              'clearance_minutes': value, 'status': self.current['status'],
                              'pressure_pct': capacity['pressure_pct'], 'deadline_risk': capacity['deadline_risk'],
                              'unfinished_work': self.current['unfinished_work']})
        if self.minute == self.order_cutoff:
            self.open_at_intake_cutoff = self.current['open_tickets']
            self.note('MONITOR', 'Order intake closed',
                      f'Scheduled cutoff at {clock(self.order_cutoff)}. '
                      f'{self.open_at_intake_cutoff} accepted tickets remain. Kitchen continues production.')
        if self.minute == self.close_minute:
            self.open_at_close = self.current['open_tickets']
        if self.minute >= self.close_minute:
            self.complete = (not self.current['open_tickets'] and not self.overloaded
                             and not any(p['ticket_id'] is None for p in self.parties)
                             and all(t['status'] == 'done' for t in self.tasks))
            if self.complete:
                self.note('MONITOR', 'Kitchen cleared', 'All accepted tickets and outstanding kitchen tasks are complete.')
        return self.snapshot() if snapshot else None

    def apply_platform_control(self, provider, command):
        receiver = self.platforms[provider]
        if command['command_id'] not in receiver['command_ids']:
            receiver['command_ids'].append(command['command_id'])
            receiver['order_state'] = command['state']
            receiver['extra_minutes'] = command['extra_minutes']
            receiver['busy_until'] = self.close_minute if command['state'] == 'Busy Mode' else None
            receiver['status_updated_at'] = clock(self.minute)
            self.control_history.append({'platform': provider, 'state': command['state'], 'time': clock(self.minute)})
            self.note('APP_STATUS', provider+' · '+command['state'], 'Order availability updated.',
                      {'platform': provider, 'state': command['state'], 'time': clock(self.minute)})
        for pending in self.pending_controls:
            if pending['payload'] == command and provider in pending['remaining']:
                pending['remaining'].remove(provider)

    def platform_statuses(self):
        controls = {}
        for name, receiver in self.platforms.items():
            busy_until = receiver.get('busy_until')
            busy = busy_until is not None and self.minute < busy_until
            state = (receiver['order_state'] if self.config.get('intervention') == 'auto' else
                     'Closed' if self.minute >= self.order_cutoff else
                     'Paused' if self.ordering_paused else
                     'Busy Mode' if busy else 'Accepting Orders')
            controls[name] = {
                'state': state, 'mode': 'local_simulation',
                'updated_at': receiver.get('status_updated_at'),
                'pending': any(name in c['remaining'] for c in self.pending_controls),
                'extra_minutes': receiver.get('extra_minutes', self.config.get('busy_extra_minutes')) if state == 'Busy Mode' else 0,
                'busy_until': clock(busy_until) if state == 'Busy Mode' else None,
                'effect': 'Delivery ETA' if name == 'Grubhub' else 'Preparation time',
                'reason': 'Service ended' if state == 'Closed' else
                          'No tested menu route fits' if state == 'Paused' and self.schedule_admission else
                          'Confirmed overload' if state in ('Paused', 'Busy Mode') else 'Orders open',
                'resume': 'When a menu route fits and this app acknowledges reopening' if self.schedule_admission else 'After confirmed recovery during service',
                'control': 'Stop Taking Orders' if name == 'Grubhub' else 'Pause New Orders',
            }
        return controls

    def snapshot(self):
        kitchen = dict(self.current)
        kitchen.setdefault('status', 'NORMAL')
        return deepcopy({'calibration': self.calibration, 'config': {k: v for k, v in self.config.items() if not k.startswith('_')}, 'plan': self.plan, 'step': self.step_number,
                         'total_steps': self.total_steps, 'complete': self.complete,
                         'intake_closed': self.minute >= self.order_cutoff,
                         'open_at_intake_cutoff': self.open_at_intake_cutoff, 'open_at_close': self.open_at_close,
                         'last_ticket_ready': clock(self.last_ticket_ready) if self.last_ticket_ready is not None else None,
                         'order_cutoff': clock(self.order_cutoff), 'seating_cutoff': clock(self.seating_cutoff),
                         'online_quote': self.online_quote(),
                         'throttled': self.ordering_paused and self.minute < self.order_cutoff,
                         'online_demand': dict(self.online_demand),
                         'offered_menu_counts': dict(self.offered_menu_counts),
                         'ordering_controls': self.platform_statuses(),
                         'agent_decision': {
                             'requested_state': self.control_target if self.config.get('intervention') == 'auto' else None,
                             'overload_checks': self.growth_checks,
                             'recovery_checks': self.recovery_checks,
                             'escalation_checks': self.auto_growth_checks,
                             'required_checks': PERSISTENCE_CHECKS,
                             'check_interval_minutes': STEP_MINUTES,
                         },
                         'online_intake_pct': 100 if self.online_quote() else 0,
                         'kitchen': kitchen, 'platforms': self.platforms, 'events': self.events,
                         'timeline': self.timeline, 'control_history': self.control_history,
                         'pending_controls': sum(len(c['remaining']) for c in self.pending_controls),
                         'pending_notifications': sum(len(n['remaining']) for n in self.pending),
                         'agent_mode': 'Kitchen capacity control agent', 'integration_mode': 'Local mock HTTP API'})
