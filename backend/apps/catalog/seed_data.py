"""Deterministic generator of SIMULATED demo data (pure Python, no Django).

Airports and their time zones are real public facts. The airlines are
FICTIONAL (invented names and codes). Flights, fares, seat counts and baggage
prices are generated and are never live quotes. The same inputs always give
the same output, so demos and tests are reproducible.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Optional
from zoneinfo import ZoneInfo

from apps.common.money import percent_of, to_money


@dataclass(frozen=True)
class AirportSeed:
    code: str
    name: str
    city: str
    country_code: str
    timezone: str


@dataclass(frozen=True)
class AirlineSeed:
    code: str
    name: str
    country_code: str


@dataclass(frozen=True)
class BaggageSeed:
    cabin_bag_kg: int
    checked_pieces_included: int
    checked_kg_per_piece: int
    extra_kg_price: Optional[Decimal]
    extra_piece_price: Optional[Decimal]
    extra_price_certainty: str


@dataclass(frozen=True)
class FareSeed:
    cabin_class: str
    base_fare: Decimal
    taxes: Decimal
    seats_total: int
    seats_available: int
    is_refundable: bool
    baggage: BaggageSeed


@dataclass(frozen=True)
class FlightSeed:
    airline_code: str
    flight_number: str
    origin: str
    destination: str
    departure_at: datetime       # timezone-aware
    arrival_at: datetime
    aircraft_type: str
    fares: tuple


AIRPORTS = (
    AirportSeed("CAI", "Cairo International Airport", "Cairo", "EG", "Africa/Cairo"),
    AirportSeed("DXB", "Dubai International Airport", "Dubai", "AE", "Asia/Dubai"),
    AirportSeed("IST", "Istanbul Airport", "Istanbul", "TR", "Europe/Istanbul"),
    AirportSeed("LHR", "London Heathrow Airport", "London", "GB", "Europe/London"),
    AirportSeed("CDG", "Paris Charles de Gaulle Airport", "Paris", "FR", "Europe/Paris"),
    AirportSeed("FRA", "Frankfurt Airport", "Frankfurt", "DE", "Europe/Berlin"),
    AirportSeed("JFK", "John F. Kennedy International Airport", "New York", "US", "America/New_York"),
    AirportSeed("DOH", "Hamad International Airport", "Doha", "QA", "Asia/Qatar"),
    AirportSeed("RUH", "King Khalid International Airport", "Riyadh", "SA", "Asia/Riyadh"),
    AirportSeed("JED", "King Abdulaziz International Airport", "Jeddah", "SA", "Asia/Riyadh"),
    AirportSeed("AMS", "Amsterdam Airport Schiphol", "Amsterdam", "NL", "Europe/Amsterdam"),
    AirportSeed("MAD", "Adolfo Suarez Madrid-Barajas Airport", "Madrid", "ES", "Europe/Madrid"),
    AirportSeed("FCO", "Leonardo da Vinci-Fiumicino Airport", "Rome", "IT", "Europe/Rome"),
    AirportSeed("ATH", "Athens International Airport", "Athens", "GR", "Europe/Athens"),
    AirportSeed("SIN", "Singapore Changi Airport", "Singapore", "SG", "Asia/Singapore"),
    AirportSeed("BKK", "Suvarnabhumi Airport", "Bangkok", "TH", "Asia/Bangkok"),
    AirportSeed("NRT", "Narita International Airport", "Tokyo", "JP", "Asia/Tokyo"),
    AirportSeed("LAX", "Los Angeles International Airport", "Los Angeles", "US", "America/Los_Angeles"),
    AirportSeed("YYZ", "Toronto Pearson International Airport", "Toronto", "CA", "America/Toronto"),
    AirportSeed("SYD", "Sydney Kingsford Smith Airport", "Sydney", "AU", "Australia/Sydney"),
)

# FICTIONAL airlines: invented names. Codes are placeholders and may coincide with real ones.
AIRLINES = (
    AirlineSeed("X1", "Nile Crest Airways", "EG"),
    AirlineSeed("X2", "Meridian Air", "DE"),
    AirlineSeed("X3", "Azure Wings", "AE"),
    AirlineSeed("X4", "Polar Route Airlines", "GB"),
    AirlineSeed("X5", "Sahara Express", "SA"),
    AirlineSeed("X6", "Orchid Pacific", "SG"),
    AirlineSeed("X7", "Cedar Skies", "TR"),
    AirlineSeed("X8", "Atlas Connect", "FR"),
)

# (extra kg price, extra piece price, certainty). X4 publishes no extra-baggage prices -> UNAVAILABLE in quotes.
BAGGAGE_PRICING = {
    "X1": ("9.00", "50.00", "CONFIRMED"), "X2": ("7.50", "45.00", "ESTIMATED"),
    "X3": ("11.00", "60.00", "CONFIRMED"), "X4": (None, None, "CONFIRMED"),
    "X5": ("8.00", "40.00", "CONFIRMED"), "X6": ("12.00", "70.00", "ESTIMATED"),
    "X7": ("6.50", "35.00", "CONFIRMED"), "X8": ("10.00", "55.00", "CONFIRMED"),
}

# (origin, destination, nominal duration in minutes). Each route is generated in both directions.
ROUTES = (
    ("CAI", "DXB", 210), ("CAI", "IST", 135), ("CAI", "LHR", 300), ("CAI", "CDG", 285), ("CAI", "FRA", 270),
    ("CAI", "DOH", 200), ("CAI", "RUH", 150), ("CAI", "JED", 120), ("CAI", "ATH", 110),
    ("IST", "LHR", 240), ("IST", "FRA", 200), ("IST", "ATH", 100),
    ("DXB", "LHR", 450), ("DXB", "SIN", 440), ("DXB", "BKK", 380), ("DXB", "DOH", 75),
    ("LHR", "JFK", 480), ("LHR", "CDG", 80), ("LHR", "AMS", 80),
    ("FRA", "JFK", 510), ("CDG", "JFK", 500), ("DOH", "SIN", 460),
    ("AMS", "MAD", 150), ("MAD", "FCO", 160), ("FCO", "ATH", 125),
    ("JFK", "LAX", 380), ("YYZ", "JFK", 90), ("LAX", "NRT", 690),
    ("SIN", "SYD", 470), ("NRT", "SIN", 440), ("BKK", "NRT", 370),
    ("RUH", "JED", 110), ("JED", "DXB", 170),
)

AIRCRAFT = ("A320", "A321", "B737-800", "B787-9", "A330-300", "B777-300ER", "A350-900", "E190")
CABIN_MULTIPLIER = {"ECONOMY": Decimal("1"), "PREMIUM_ECONOMY": Decimal("1.6"),
                    "BUSINESS": Decimal("3.2"), "FIRST": Decimal("5")}
CABIN_SEATS = {"ECONOMY": 150, "PREMIUM_ECONOMY": 24, "BUSINESS": 24, "FIRST": 8}
DEPARTURE_HOURS = (6, 8, 10, 13, 16, 19, 22)
DEPARTURE_MINUTES = (0, 15, 30, 45)
LONG_HAUL_MINUTES = 420


def _baggage(airline_code: str, cabin: str, rng: random.Random) -> BaggageSeed:
    kg_price, piece_price, certainty = BAGGAGE_PRICING[airline_code]
    pieces = {"ECONOMY": 1 if rng.random() > 0.25 else 0, "PREMIUM_ECONOMY": 1, "BUSINESS": 2, "FIRST": 3}[cabin]
    return BaggageSeed(
        cabin_bag_kg={"ECONOMY": 7, "PREMIUM_ECONOMY": 8, "BUSINESS": 12, "FIRST": 12}[cabin],
        checked_pieces_included=pieces,
        checked_kg_per_piece=23 if cabin in ("ECONOMY", "PREMIUM_ECONOMY") else 32,
        extra_kg_price=None if kg_price is None else to_money(kg_price),
        extra_piece_price=None if piece_price is None else to_money(piece_price),
        extra_price_certainty=certainty,
    )


def _fares(airline_code: str, minutes: int, day: date, rng: random.Random) -> tuple:
    weekend_bump = 0.10 if day.weekday() >= 4 else 0.0
    factor = 0.85 + rng.random() * 0.5 + weekend_bump
    economy = to_money(Decimal(round((minutes * 42 + 3500) * factor)) / 100)
    cabins = ["ECONOMY", "PREMIUM_ECONOMY", "BUSINESS"] + (["FIRST"] if minutes >= LONG_HAUL_MINUTES else [])
    fares = []
    for cabin in cabins:
        total = CABIN_SEATS[cabin]
        sold_out = rng.random() < 0.03
        available = 0 if sold_out else rng.randint(int(total * 0.2), total)
        base = to_money(economy * CABIN_MULTIPLIER[cabin])
        refundable = True if cabin != "ECONOMY" else rng.random() < 0.4
        fares.append(FareSeed(cabin, base, percent_of(base, 12), total, available, refundable,
                              _baggage(airline_code, cabin, rng)))
    return tuple(fares)


def generate_flight_seeds(start: date, days: int, seed: int = 20260101) -> list:
    """Flights for ``days`` days starting the day after ``start``."""
    if days < 1:
        raise ValueError("days must be at least 1")
    rng = random.Random(seed)
    zones = {a.code: ZoneInfo(a.timezone) for a in AIRPORTS}
    used_numbers: dict = {code: set() for code in (a.code for a in AIRLINES)}
    flights = []
    for first, second, minutes in ROUTES:
        carriers = rng.sample(AIRLINES, 2)
        slots = 2 if minutes <= 480 else 1
        for origin, destination in ((first, second), (second, first)):
            for slot in range(slots):
                airline = carriers[slot % 2]
                number = rng.randint(100, 999)
                while number in used_numbers[airline.code]:
                    number = rng.randint(100, 999)
                used_numbers[airline.code].add(number)
                hour, minute = rng.choice(DEPARTURE_HOURS), rng.choice(DEPARTURE_MINUTES)
                aircraft = rng.choice(AIRCRAFT)
                for offset in range(1, days + 1):
                    day = start + timedelta(days=offset)
                    departure = datetime.combine(day, time(hour, minute), tzinfo=zones[origin])
                    flights.append(FlightSeed(
                        airline_code=airline.code, flight_number=f"{airline.code}{number}",
                        origin=origin, destination=destination,
                        departure_at=departure, arrival_at=departure + timedelta(minutes=minutes),
                        aircraft_type=aircraft, fares=_fares(airline.code, minutes, day, rng),
                    ))
    return flights
