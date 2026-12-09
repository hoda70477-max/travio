"""Flight search: database selection here, filtering/sorting in the pure ``ranking`` module."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Optional, Sequence
from zoneinfo import ZoneInfo

from django.db.models import Prefetch
from django.utils import timezone

from apps.pricing.domain import Quote

from .models import Airport, Fare, Flight, FlightStatus
from .pricing_preview import preview_quote
from .ranking import ResultFilters, filter_and_sort


@dataclass(frozen=True)
class SearchCriteria:
    origin: Airport
    destination: Airport
    date: date                         # the DEPARTURE date in the origin airport's local time
    passengers: int = 1
    cabin: str = "ECONOMY"
    airlines: Sequence[str] = ()
    filters: ResultFilters = ResultFilters()


@dataclass(frozen=True)
class SearchResult:
    flight: Flight
    fare: Fare
    passengers: int
    quote: Quote


def local_day_window(day: date, tz_name: str):
    """UTC-comparable [start, end) datetimes covering one local calendar day."""
    zone = ZoneInfo(tz_name)
    start = datetime.combine(day, time.min, tzinfo=zone)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=zone)
    return start, end


def search_flights(criteria: SearchCriteria) -> list:
    start, end = local_day_window(criteria.date, criteria.origin.timezone)
    fares = Fare.objects.filter(
        cabin_class=criteria.cabin, seats_available__gte=criteria.passengers,
    ).select_related("baggage")
    flights = (
        Flight.objects.filter(
            origin=criteria.origin, destination=criteria.destination,
            status=FlightStatus.SCHEDULED, airline__is_active=True,
            departure_at__gte=start, departure_at__lt=end, departure_at__gt=timezone.now(),
        )
        .select_related("airline", "origin", "destination")
        .prefetch_related(Prefetch("fares", queryset=fares, to_attr="matching_fares"))
    )
    if criteria.airlines:
        flights = flights.filter(airline__code__in=list(criteria.airlines))

    results = []
    for flight in flights:
        if not flight.matching_fares:
            continue
        fare = flight.matching_fares[0]
        results.append(SearchResult(flight, fare, criteria.passengers, preview_quote(fare, criteria.passengers)))
    return filter_and_sort(results, criteria.filters, origin_tz=criteria.origin.timezone)
