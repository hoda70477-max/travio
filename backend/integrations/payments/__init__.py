from .base import GatewayResult, PaymentGateway
from .simulated import SimulatedGateway


def get_gateway() -> PaymentGateway:
    """The only gateway is the simulator. Real processing needs explicit owner authorisation."""
    return SimulatedGateway()


__all__ = ["GatewayResult", "PaymentGateway", "SimulatedGateway", "get_gateway"]
