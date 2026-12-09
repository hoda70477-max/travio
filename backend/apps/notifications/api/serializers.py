from rest_framework import serializers

from apps.notifications.models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    booking_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Notification
        fields = ("id", "kind", "title", "body", "booking_id", "is_read", "created_at")
