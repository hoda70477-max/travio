from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from apps.core.models import UUIDTimeStampedModel


class Airline(UUIDTimeStampedModel):
    code = models.CharField(
        max_length=2, unique=True,
        validators=[RegexValidator(r"^[A-Z0-9]{2}$", "Use a 2-character uppercase code, e.g. X1.")],
    )
    name = models.CharField(max_length=120)
    country_code = models.CharField(
        max_length=2, validators=[RegexValidator(r"^[A-Z]{2}$", "Use a 2-letter uppercase ISO country code.")],
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class AirlineStaff(UUIDTimeStampedModel):
    """Links an airline-staff user to the one airline they manage."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="airline_membership")
    airline = models.ForeignKey(Airline, on_delete=models.PROTECT, related_name="staff")

    def __str__(self):
        return f"{self.user.email} @ {self.airline.code}"
