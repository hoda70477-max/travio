"""Bridges catalog models to the framework-free pricing engine (apps.pricing.domain)."""
from apps.pricing.domain import PassengerSelection, Quote, build_quote
from apps.pricing.rules import service_fee_rule


def preview_quote(fare, passengers: int = 1) -> Quote:
    """Itemised price for ``passengers`` travellers with no optional extras."""
    return build_quote(
        currency=fare.currency,
        base_fare_per_passenger=fare.base_fare,
        taxes_per_passenger=fare.taxes,
        baggage_policy=fare.baggage.to_domain(),
        selections=[PassengerSelection() for _ in range(passengers)],
        service_fee_rule=service_fee_rule(),
    )


def quote_to_dict(quote: Quote) -> dict:
    return {
        "currency": quote.currency,
        "lines": [
            {
                "line_type": line.line_type.value,
                "description": line.description,
                "amount": None if line.amount is None else str(line.amount),
                "certainty": line.certainty.value,
                "passenger_index": line.passenger_index,
            }
            for line in quote.lines
        ],
        "confirmed_total": str(quote.confirmed_total),
        "estimated_total": str(quote.estimated_total),
        "total": str(quote.total),
        "is_complete": quote.is_complete,
        "is_simulated": True,
        "note": "Simulated quote, not a live airline price. Optional extras (e.g. extra baggage) are added at checkout.",
    }
