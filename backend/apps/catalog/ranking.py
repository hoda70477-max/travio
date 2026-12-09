"""Filtering and sorting of flight-search results (pure Python, no Django).

Works on any objects exposing ``.flight`` (departure_at, arrival_at,
duration_minutes), ``.quote.total`` and ``.passengers``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from decimal import Decimal
from typing import Optional, Sequence
from zoneinfo import ZoneInfo

SORT_FIELDS = ("price", "duration", "departure", "arrival")
SORT_CHOICES = SORT_FIELDS + tuple(f"-{f}" for f in SORT_FIELDS)


@dataclass(frozen=True)
class ResultFilters:
    min_price: Optional[Decimal] = None      # per passenger, all-in (fare + taxes + platform fees)
    max_price: Optional[Decimal] = None
    departure_after: Optional[time] = None   # local time at the origin airport
    departure_before: Optional[time] = None
    sort: str = "price"


def local_time_of_day(moment: datetime, tz_name: str) -> time:
    return moment.astimezone(ZoneInfo(tz_name)).time()


def filter_and_sort(results: Sequence, filters: ResultFilters, *, origin_tz: str) -> list:
    field = filters.sort.lstrip("-")
    if field not in SORT_FIELDS:
        raise ValueError(f"Unknown sort '{filters.sort}'. Choose from {SORT_CHOICES}.")
    selected = []
    for result in results:
        per_passenger = result.quote.total / result.passengers
        if filters.min_price is not None and per_passenger < filters.min_price:
            continue
        if filters.max_price is not None and per_passenger > filters.max_price:
            continue
        time_of_day = local_time_of_day(result.flight.departure_at, origin_tz)
        if filters.departure_after is not None and time_of_day < filters.departure_after:
            continue
        if filters.departure_before is not None and time_of_day > filters.departure_before:
            continue
        selected.append(result)
    keys = {
        "price": lambda r: r.quote.total,
        "duration": lambda r: r.flight.duration_minutes,
        "departure": lambda r: r.flight.departure_at,
        "arrival": lambda r: r.flight.arrival_at,
    }
    key = keys[field]
    return sorted(selected, key=lambda r: (key(r), r.flight.departure_at), reverse=filters.sort.startswith("-"))
