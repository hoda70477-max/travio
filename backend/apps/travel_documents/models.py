from django.core.validators import RegexValidator
from django.db import models

from apps.core.models import UUIDTimeStampedModel
from apps.passengers.models import Passenger
from apps.travel_documents.domain import DocumentType, VerificationStatus


class TravelDocument(UUIDTimeStampedModel):
    passenger = models.ForeignKey(
        Passenger,
        on_delete=models.CASCADE,
        related_name="travel_documents",
    )
    document_type = models.CharField(
        max_length=32,
        choices=[
            (item.value, item.value.replace("_", " ").title())
            for item in DocumentType
        ],
    )
    issuing_country = models.CharField(
        max_length=2,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{2}$",
                message="Use a 2-letter uppercase country code, e.g. EG.",
            )
        ],
    )
    expiry_date = models.DateField()
    verification_status = models.CharField(
        max_length=16,
        choices=[
            (item.value, item.value.title())
            for item in VerificationStatus
        ],
        default=VerificationStatus.PENDING.value,
    )

    class Meta:
        ordering = ["expiry_date", "document_type"]

    def __str__(self):
        return f"{self.document_type} - {self.passenger}"
