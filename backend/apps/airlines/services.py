from django.db import transaction

from apps.accounts import services as account_services
from apps.accounts.models import Role

from .models import AirlineStaff


@transaction.atomic
def create_airline_staff(*, airline, email, password, first_name, last_name):
    user = account_services.create_user(
        email=email, password=password, first_name=first_name, last_name=last_name, role=Role.AIRLINE_STAFF,
    )
    AirlineStaff.objects.create(user=user, airline=airline)
    return user
