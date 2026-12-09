from django.conf import settings
from django.db import models

from apps.core.models import UUIDTimeStampedModel


class AuditLog(UUIDTimeStampedModel):
    """Append-only record of important actions. Never store passwords, tokens, card or document numbers here."""

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    action = models.CharField(max_length=60)
    entity_type = models.CharField(max_length=40)
    entity_id = models.CharField(max_length=64)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["entity_type", "entity_id"], name="audit_entity_idx")]
