import datetime as dt
import re

from rest_framework import serializers

from apps.passengers.models import Passenger

NAME_RE = re.compile(r"^[^\W\d_]+(?:[ '\-][^\W\d_]+)*$")       # letters, spaces, hyphens, apostrophes


class PassengerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Passenger
        fields = ("id", "first_name", "last_name", "date_of_birth", "nationality")
        read_only_fields = ("id",)

    def _clean_name(self, value):
        value = " ".join(value.split())
        if not NAME_RE.match(value):
            raise serializers.ValidationError("Use letters only, as printed on the travel document.")
        return value

    validate_first_name = _clean_name
    validate_last_name = _clean_name

    def validate_date_of_birth(self, value):
        today = dt.date.today()
        if value > today:
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        if value.year < today.year - 120:
            raise serializers.ValidationError("Please check the date of birth.")
        return value

    def validate(self, attrs):
        owner = self.context["request"].user
        probe = {**{f: getattr(self.instance, f) for f in ("first_name", "last_name", "date_of_birth")}, **attrs} \
            if self.instance else attrs
        duplicates = Passenger.objects.filter(owner=owner, first_name=probe["first_name"],
                                              last_name=probe["last_name"], date_of_birth=probe["date_of_birth"])
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError("You already saved this passenger.")
        return attrs
