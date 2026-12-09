import unittest
from datetime import date, timedelta
from decimal import Decimal

from apps.catalog import seed_data as sd

START = date(2030, 1, 1)


class SeedDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flights = sd.generate_flight_seeds(START, 5)

    def test_routes_only_use_known_airports_and_airlines(self):
        airports = {a.code for a in sd.AIRPORTS}
        for origin, destination, minutes in sd.ROUTES:
            self.assertIn(origin, airports)
            self.assertIn(destination, airports)
            self.assertNotEqual(origin, destination)
            self.assertGreater(minutes, 0)
        self.assertEqual({f.airline_code for f in self.flights} - {a.code for a in sd.AIRLINES}, set())

    def test_airport_codes_and_zones_are_valid(self):
        from zoneinfo import ZoneInfo
        self.assertEqual(len({a.code for a in sd.AIRPORTS}), len(sd.AIRPORTS))
        for airport in sd.AIRPORTS:
            self.assertRegex(airport.code, r"^[A-Z]{3}$")
            ZoneInfo(airport.timezone)

    def test_is_deterministic(self):
        again = sd.generate_flight_seeds(START, 5)
        self.assertEqual(self.flights, again)

    def test_volume_and_date_range(self):
        self.assertGreater(len(self.flights), 300)
        for f in self.flights:
            local_day = f.departure_at.date()
            self.assertGreaterEqual(local_day, START + timedelta(days=1))
            self.assertLessEqual(local_day, START + timedelta(days=5))

    def test_flights_are_internally_consistent(self):
        keys = set()
        for f in self.flights:
            self.assertIsNotNone(f.departure_at.tzinfo)
            self.assertGreater(f.arrival_at, f.departure_at)
            self.assertNotEqual(f.origin, f.destination)
            self.assertTrue(f.flight_number.startswith(f.airline_code))
            key = (f.airline_code, f.flight_number, f.departure_at)
            self.assertNotIn(key, keys)
            keys.add(key)

    def test_fares(self):
        for f in self.flights:
            cabins = [fare.cabin_class for fare in f.fares]
            self.assertEqual(len(cabins), len(set(cabins)))
            self.assertIn("ECONOMY", cabins)
            minutes = (f.arrival_at - f.departure_at).total_seconds() / 60
            self.assertEqual("FIRST" in cabins, minutes >= sd.LONG_HAUL_MINUTES)
            by_cabin = {fare.cabin_class: fare for fare in f.fares}
            self.assertGreater(by_cabin["BUSINESS"].base_fare, by_cabin["ECONOMY"].base_fare)
            for fare in f.fares:
                self.assertGreater(fare.base_fare, Decimal("0"))
                self.assertEqual(fare.base_fare, fare.base_fare.quantize(Decimal("0.01")))
                self.assertGreater(fare.taxes, Decimal("0"))
                self.assertGreaterEqual(fare.seats_available, 0)
                self.assertLessEqual(fare.seats_available, fare.seats_total)

    def test_one_airline_has_unavailable_extra_baggage_prices(self):
        for f in self.flights:
            for fare in f.fares:
                if f.airline_code == "X4":
                    self.assertIsNone(fare.baggage.extra_kg_price)
                    self.assertIsNone(fare.baggage.extra_piece_price)
                else:
                    self.assertIsNotNone(fare.baggage.extra_kg_price)
        self.assertTrue(any(f.airline_code == "X4" for f in self.flights))

    def test_departure_uses_origin_local_time(self):
        cai_dxb = [f for f in self.flights if f.origin == "CAI" and f.destination == "DXB"]
        self.assertGreaterEqual(len(cai_dxb), 2)
        by_slot = {}
        for f in cai_dxb:
            by_slot.setdefault(f.flight_number, set()).add((f.departure_at.hour, f.departure_at.minute))
        for slots in by_slot.values():
            self.assertEqual(len(slots), 1)       # same local departure time every day

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            sd.generate_flight_seeds(START, 0)

    def test_module_has_no_django_import(self):
        import ast, pathlib
        for name in ("seed_data.py", "ranking.py"):
            tree = ast.parse((pathlib.Path(sd.__file__).parent / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                modules = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                    [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                for module in modules:
                    self.assertNotEqual(module.split(".")[0], "django", f"{name} imports {module}")


if __name__ == "__main__":
    unittest.main()
