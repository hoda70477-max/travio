"""Account write operations. Views call these; they never touch the ORM directly."""
from django.db import IntegrityError, transaction

from apps.core.exceptions import Conflict

from .models import Role, User, UserProfile


@transaction.atomic
def create_user(*, email, password, first_name, last_name, role):
    try:
        user = User.objects.create_user(
            email=email, password=password, first_name=first_name, last_name=last_name, role=role,
        )
    except IntegrityError as exc:       # lost a race with a concurrent registration
        raise Conflict("An account with this email already exists.") from exc
    UserProfile.objects.create(user=user)
    return user


def register_passenger(*, email, password, first_name, last_name):
    """Self-service registration always creates a PASSENGER. Roles can never be chosen by the caller."""
    return create_user(email=email, password=password, first_name=first_name,
                       last_name=last_name, role=Role.PASSENGER)


def ensure_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile
