import re

from djoser.serializers import UserCreateSerializer, UserSerializer
from rest_framework import serializers

from .models import CustomUser, UserProfile

PHONE_RE = re.compile(r"^\+?[0-9]{7,15}$")


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = ["profile_pic", "address", "latitude", "longitude"]

    def validate_latitude(self, value):
        if value is not None and not (-90 <= float(value) <= 90):
            raise serializers.ValidationError("Latitude must be between -90 and 90.")
        return value

    def validate_longitude(self, value):
        if value is not None and not (-180 <= float(value) <= 180):
            raise serializers.ValidationError("Longitude must be between -180 and 180.")
        return value


class CustomUserCreateSerializer(UserCreateSerializer):
    class Meta(UserCreateSerializer.Meta):
        model = CustomUser
        fields = tuple(UserCreateSerializer.Meta.fields) + (
            "first_name",
            "last_name",
            "phone_number",
            "role",
        )

    def validate_phone_number(self, value):
        if value and not PHONE_RE.match(value.replace(" ", "").replace("-", "")):
            raise serializers.ValidationError("Enter a valid phone number.")
        return value

    def create(self, validated_data):
        # New recyclers always start unverified; an admin approves them in
        # the Django admin before they can access customer pickup locations.
        validated_data["is_verified_recycler"] = False
        return self.model.objects.create_user(**validated_data)


class CustomUserSerializer(UserSerializer):
    profile = UserProfileSerializer(required=False)
    # Convenience top-level upload field (multipart): PATCH auth/users/me/
    # with form field "avatar". Stored on the nested profile.
    avatar = serializers.ImageField(write_only=True, required=False)

    class Meta(UserSerializer.Meta):
        model = CustomUser
        fields = (
            "id",
            "first_name",
            "last_name",
            "phone_number",
            "role",
            "email",
            "is_verified_recycler",
            "date_joined",
            "profile",
            "avatar",
        )
        read_only_fields = ("id", "email", "role", "is_verified_recycler", "date_joined")

    def validate_phone_number(self, value):
        if value and not PHONE_RE.match(value.replace(" ", "").replace("-", "")):
            raise serializers.ValidationError("Enter a valid phone number.")
        return value

    def update(self, instance, validated_data):
        profile_data = validated_data.pop("profile", None)
        profile_pic = validated_data.pop("avatar", None)
        if profile_pic is not None:
            profile_data = {**(profile_data or {}), "profile_pic": profile_pic}
        instance = super().update(instance, validated_data)
        if profile_data is not None:
            profile, _ = UserProfile.objects.get_or_create(user=instance)
            for field, value in profile_data.items():
                setattr(profile, field, value)
            profile.save()
        return instance
