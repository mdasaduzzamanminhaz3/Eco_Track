from django.utils import timezone
from rest_framework import serializers

from users.serializers import CustomUserSerializer

from .models import PickupRequest, RecyclingHub, WasteCategory

MAX_WEIGHT_KG = 1000


class WasteCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = WasteCategory
        fields = ["id", "name", "carbon_multiplier", "points_multiplier"]


class RecyclingHubSerializer(serializers.ModelSerializer):
    class Meta:
        model = RecyclingHub
        fields = [
            "id",
            "name",
            "address",
            "latitude",
            "longitude",
            "accepted_categories",
            "opening_hours",
        ]


class PickupRequestSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)
    recycler = CustomUserSerializer(read_only=True)
    category_detail = WasteCategorySerializer(source="category", read_only=True)

    class Meta:
        model = PickupRequest
        fields = [
            "id",
            "user",
            "recycler",
            "category",
            "category_detail",
            "estimated_weight",
            "actual_weight",
            "pickup_address",
            "notes",
            "scheduled_date",
            "scheduled_slot",
            "latitude",
            "longitude",
            "status",
            "created_at",
            "updated_at",
        ]
        # Status/actual_weight/recycler change ONLY through the accept,
        # complete and cancel actions — never through generic PATCH. This
        # closes the self-credit-points exploit.
        read_only_fields = [
            "id",
            "user",
            "recycler",
            "status",
            "actual_weight",
            "created_at",
            "updated_at",
        ]

    def validate_estimated_weight(self, value):
        if value is None or float(value) <= 0:
            raise serializers.ValidationError("Estimated weight must be greater than zero.")
        if float(value) > MAX_WEIGHT_KG:
            raise serializers.ValidationError(
                f"Estimated weight cannot exceed {MAX_WEIGHT_KG} kg per pickup."
            )
        return value

    def validate_latitude(self, value):
        if value is not None and not (-90 <= float(value) <= 90):
            raise serializers.ValidationError("Latitude must be between -90 and 90.")
        return value

    def validate_longitude(self, value):
        if value is not None and not (-180 <= float(value) <= 180):
            raise serializers.ValidationError("Longitude must be between -180 and 180.")
        return value

    def validate_scheduled_date(self, value):
        if value is not None and value < timezone.localdate():
            raise serializers.ValidationError("Scheduled date cannot be in the past.")
        return value

    def validate(self, attrs):
        # Date and slot come as a pair (both set = scheduled, both empty
        # = flexible). Half a schedule is meaningless to the recycler.
        date = attrs.get("scheduled_date", getattr(self.instance, "scheduled_date", None))
        slot = attrs.get("scheduled_slot", getattr(self.instance, "scheduled_slot", ""))
        if bool(date) != bool(slot):
            raise serializers.ValidationError(
                "Choose both a scheduled date and a time slot, or leave both empty for flexible timing."
            )
        lat = attrs.get("latitude", getattr(self.instance, "latitude", None))
        lng = attrs.get("longitude", getattr(self.instance, "longitude", None))
        if (lat is None) != (lng is None):
            raise serializers.ValidationError(
                "Latitude and longitude must be provided together."
            )
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        viewer = getattr(request, "user", None)
        # Privacy: a recycler browsing the pending feed must not see the
        # customer's email, phone, exact address or coordinates until they
        # have accepted the job.
        if (
            viewer is not None
            and viewer.is_authenticated
            and not viewer.is_staff
            and getattr(viewer, "role", None) == "RECYCLER"
            and instance.status == "PENDING"
            and instance.recycler_id != viewer.id
        ):
            data["user"] = {
                "id": str(instance.user_id),
                "first_name": instance.user.first_name,
                "last_name": "",
                "role": instance.user.role,
            }
            data["pickup_address"] = "Exact address shared after acceptance"
            data["notes"] = ""
            data["latitude"] = None
            data["longitude"] = None
        return data
