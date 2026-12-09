from .models import AuditLog


def record(actor, action, entity, **metadata):
    """Write one audit entry. ``entity`` is any model instance with a pk."""
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None, action=action,
        entity_type=entity.__class__.__name__, entity_id=str(entity.pk), metadata=metadata,
    )
