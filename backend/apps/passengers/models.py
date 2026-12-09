from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from apps.core.models import UUIDTimeStampedModel


class Passenger(UUIDTimeStampedModel):
    """A person who travels. Separate from the account holder: one user can book for many people."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="passengers")
    first_name = models.CharField(max_length=100)       # as printed on the travel document
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    nationality = models.CharField(max_length=2, validators=[RegexValidator(r"^[A-Z]{2}$", "2-letter ISO code, e.g. EG.")])

    class Meta:
        ordering = ["last_name", "first_name"]
        constraints = [models.UniqueConstraint(fields=["owner", "first_name", "last_name", "date_of_birth"],
                                               name="passenger_unique_per_owner")]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"
