"""Build anonymous simulation aggregates from the supplied Toast exports.

Run with openpyxl installed. Raw exports stay outside the repository.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path


def classify(row):
    option = row['Dining Options'].strip()
    provider = next((p for p in ('DoorDash', 'Uber Eats', 'Grubhub') if option.startswith(p)), None)
    origin = provider or ('Toast online' if option.startswith('Online Ordering') else
                          'In-store' if row['Order Source'] == 'In Store' else 'Unspecified')
    if option == 'Dine In':
        return 'Dine-in', origin, 'explicit'
    if not option:
        if row['Table'].strip() and row['Order Source'] == 'In Store':
            return 'Dine-in', origin, 'inferred from table'
        return 'Unknown', origin, 'unresolved'
    if 'Takeout' in option or option == 'Take Out':
        return 'Pickup', origin, 'explicit'
    if 'Delivery' in option:
        return 'Delivery', origin, 'explicit'
    return 'Unknown', origin, 'unresolved'


def build(order_file, product_file):
    import openpyxl
    rows = list(csv.DictReader(order_file.open(encoding='cp1252', newline='')))
    ids = [r['Order Id'] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate Order Id: reconcile before importing')
    days = {}
    channels = Counter()
    classifications = Counter()
    options = Counter()
    outside = 0
    for row in rows:
        if row['Voided'].lower() != 'false':
            continue
        dt = datetime.strptime(row['Opened'], '%m/%d/%y %I:%M %p')
        channel, origin, confidence = classify(row)
        day = days.setdefault(dt.date().isoformat(), {'weekday': dt.weekday(), 'counts': Counter(),
                              'guests': 0, 'party_sizes': Counter(), 'amount': 0, 'bins': Counter()})
        # Preserve raw hour in aggregates. Service simulation folds boundary orders into service hours.
        day['bins'][(dt.hour, channel, origin, confidence)] += 1
        day['counts'][channel] += 1
        day['guests'] += int(row['# of Guests'] or 0) if channel == 'Dine-in' else 0
        if channel == 'Dine-in':
            day['party_sizes'][max(1, int(row['# of Guests'] or 4))] += 1
        day['amount'] += float(row['Amount'])
        channels[(channel, origin, confidence)] += 1
        classifications[confidence] += 1
        options[row['Dining Options'] or '(blank)'] += 1
        outside += not 10 <= dt.hour < 21
    for day in days.values():
        day['bins'] = [{'hour': h, 'channel': c, 'origin': o, 'classification': f, 'count': n}
                       for (h, c, o, f), n in sorted(day['bins'].items())]
        day['amount'] = round(day['amount'], 2)
    book = openpyxl.load_workbook(product_file, read_only=True, data_only=True)
    def records(sheet):
        it = iter(book[sheet].values)
        headers = next(it)
        return [dict(zip(headers, r)) for r in it]
    groups = {str(r['masterId']): r['Menu group'] for r in records('Menu groups') if r['masterId']}
    items = [{'id': str(r['masterId']), 'name': r['Item'], 'group': groups.get(str(r['parentId']), 'Other'),
              'quantity': r['Qty sold'] or 0, 'net_sales': r['Net item amt'] or 0}
             for r in records('Items') if r['Item']]
    # Open-item text can contain customer information. Export only Food/Drink totals.
    opened = [r for r in records('Open items') if r['Open item']]
    items.append({'id': 'open-items', 'name': 'Unspecified open item', 'group': 'Open items',
                  'quantity': sum(r['Qty sold'] or 0 for r in opened),
                  'net_sales': sum(r['Net item amt'] or 0 for r in opened)})
    summary = list(book['Summary'].values)[-1]
    if abs(sum(i['quantity'] for i in items) - summary[0]) > .01:
        raise ValueError('Item quantities do not reconcile with Product Mix summary')
    return {'schema_version': 1, 'restaurant': 'Indian restaurant',
            'period': [min(days), max(days)], 'source_sha256': {
                f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in (order_file, product_file)},
            'order_rows': len(rows), 'nonvoid_orders': sum(channels.values()),
            'voided_orders': len(rows)-sum(channels.values()), 'observed_dates': len(days),
            'outside_service_orders': outside, 'classifications': dict(classifications),
            'dining_options': dict(options), 'item_quantity': summary[0], 'net_item_sales': summary[2],
            'channels': [{'channel': c, 'origin': o, 'classification': f, 'count': n}
                         for (c, o, f), n in sorted(channels.items())],
            'days': days, 'items': items,
            'limitations': ['Accepted historical orders; unavailable or abandoned demand is not observed.',
                'Opened timestamps proxy arrivals, not kitchen firing or readiness.',
                'Item frequencies are period aggregates; baskets and channel-specific item mixes are estimated.',
                'Missing dates are not assumed to be zero-demand days. Tuesday exceptions remain in the audit.',
                'Open-item names and all customer, employee, order and payment identifiers are omitted.']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('orders', type=Path)
    parser.add_argument('products', type=Path)
    parser.add_argument('--output', type=Path, default=Path('app/data/toast_profile.json'))
    args = parser.parse_args()
    result = build(args.orders, args.products)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(f"Imported {result['nonvoid_orders']} orders and {len(result['items'])} item mappings to {args.output}")
