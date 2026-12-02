"""Service profiles and editable demand defaults for the two demonstration menus."""
from datetime import date
from american import WEEKLY_TARGETS, DINE_SHARES
from toast_data import defaults as toast_defaults

AMERICAN = 'American'
INDIAN = 'Indian'
CUISINES = (AMERICAN, INDIAN)
PROFILES = {
    AMERICAN: dict(seats=180, seat_range=[180, 200], open_hour=11, close_hour=22,
                   closed_weekdays=[], weekly_targets=WEEKLY_TARGETS,
                   hourly_shares=DINE_SHARES),
    INDIAN: dict(seats=50, seat_range=[50, 50], open_hour=10, close_hour=21,
                 closed_weekdays=[1],
                 hourly_shares=(.025, .13, .14, .07, .04, .035, .06, .15, .16, .14, .05)),
}


def service_defaults(cuisine, service_date):
    profile = PROFILES[cuisine]
    weekday = date.fromisoformat(str(service_date)).weekday()
    demand = toast_defaults(service_date) if cuisine == INDIAN else WEEKLY_TARGETS[weekday]
    if weekday in profile['closed_weekdays']:
        demand = dict.fromkeys(demand, 0)
    return {'seats': profile['seats'], **demand}
