from .models import Notification


def notify(user, kind, title, body, booking=None):
    """In-app notification. (Email is simulated: nothing is sent outside TRAVIO.)"""
    return Notification.objects.create(user=user, kind=kind, title=title, body=body, booking=booking)
