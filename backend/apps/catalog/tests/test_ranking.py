import unittest
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace as NS

from apps.catalog.ranking import ResultFilters, filter_and_sort


def result(price, departure, minutes=120, passengers=1):
    arrival = departure + timedelta(minutes=minutes)
    return NS(flight=NS(departure_at=departure, arrival_at=arrival, duration_minutes=minutes),
              quote=NS(total=Decimal(price)), passengers=passengers)


D = datetime(2031, 3, 5, 8, 0, tzinfo=timezone.utc)


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.a = result("300.00", D, 200)
        self.b = result("100.00", D + timedelta(hours=2), 400)
        self.c = result("200.00", D + timedelta(hours=1), 100)
        self.all = [self.a, self.b, self.c]

    def sort(self, sort):
        return filter_and_sort(self.all, ResultFilters(sort=sort), origin_tz="UTC")

    def test_sorts(self):
        self.assertEqual(self.sort("price"), [self.b, self.c, self.a])
        self.assertEqual(self.sort("-price"), [self.a, self.c, self.b])
        self.assertEqual(self.sort("duration"), [self.c, self.a, self.b])
        self.assertEqual(self.sort("departure"), [self.a, self.c, self.b])
        arrivals = [r.flight.arrival_at for r in self.sort("-arrival")]
        self.assertEqual(arrivals, sorted(arrivals, reverse=True))

    def test_price_filter_is_per_passenger(self):
        two_pax = result("500.00", D, passengers=2)           # 250 each
        out = filter_and_sort([self.a, two_pax], ResultFilters(max_price=Decimal("260")), origin_tz="UTC")
        self.assertEqual(out, [two_pax])
        out = filter_and_sort([self.a, two_pax], ResultFilters(min_price=Decimal("260")), origin_tz="UTC")
        self.assertEqual(out, [self.a])

    def test_time_of_day_filter_uses_origin_timezone(self):
        late = result("100", datetime(2031, 3, 5, 22, 30, tzinfo=timezone.utc))   # 00:30 next day in Cairo (UTC+2)
        f = ResultFilters(departure_after=time(0, 0), departure_before=time(1, 0))
        self.assertEqual(filter_and_sort([late], f, origin_tz="Africa/Cairo"), [late])
        self.assertEqual(filter_and_sort([late], f, origin_tz="UTC"), [])

    def test_time_window_bounds(self):
        f = ResultFilters(departure_after=time(9, 0), departure_before=time(10, 0))
        out = filter_and_sort(self.all, f, origin_tz="UTC")      # a=08:00, c=09:00, b=10:00; default sort = price
        self.assertEqual(out, [self.b, self.c])

    def test_unknown_sort_is_rejected(self):
        with self.assertRaises(ValueError):
            filter_and_sort(self.all, ResultFilters(sort="cheapest"), origin_tz="UTC")

    def test_empty(self):
        self.assertEqual(filter_and_sort([], ResultFilters(), origin_tz="UTC"), [])


if __name__ == "__main__":
    unittest.main()
