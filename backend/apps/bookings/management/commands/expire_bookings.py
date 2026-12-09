from django.core.management.base import BaseCommand

from apps.bookings.services import release_expired_holds


class Command(BaseCommand):
    help = "Expire unpaid bookings whose payment window has passed and release their seats."

    def handle(self, *args, **options):
        self.stdout.write(f"Expired {release_expired_holds()} booking(s).")
