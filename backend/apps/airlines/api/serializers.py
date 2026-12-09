from rest_framework import serializers

from apps.accounts.api.serializers import NewUserSerializer
from apps.airlines.models import Airline


class AirlineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Airline
        fields = ("id", "code", "name", "country_code", "is_active", "created_at")
        read_only_fields = ("id", "created_at")


class AirlineBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Airline
        fields = ("code", "name")


class StaffCreateSerializer(NewUserSerializer):
    pass


class StaffUserSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    role = serializers.CharField()
