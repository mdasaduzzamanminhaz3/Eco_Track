from django.contrib.auth import get_user_model
from django.db.models import Sum
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from rewards.models import UserWallet
from waste.models import PickupRequest, RecyclingHub

from .models import NewsletterSubscriber


class PublicStatsView(APIView):
    """Real aggregate numbers for the landing page (no invented stats)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        collected = PickupRequest.objects.filter(status="COLLECTED").exclude(
            user__email__iendswith="@example.com"
        )
        total_kg = collected.aggregate(total=Sum("actual_weight"))["total"] or 0
        wallet_totals = UserWallet.objects.exclude(
            user__email__iendswith="@example.com"
        ).aggregate(
            carbon=Sum("total_carbon_saved"), points=Sum("total_points")
        )
        return Response(
            {
                "collected_pickups": collected.count(),
                "total_waste_kg": round(float(total_kg), 1),
                "co2_saved_kg": round(float(wallet_totals["carbon"] or 0), 1),
                "green_points_issued": wallet_totals["points"] or 0,
                "registered_users": get_user_model()
                .objects.exclude(email__iendswith="@example.com")
                .count(),
                "recycling_hubs": RecyclingHub.objects.filter(is_active=True).count(),
            }
        )


class NewsletterSubscribeSerializer(serializers.Serializer):
    email = serializers.EmailField()


class NewsletterSubscribeView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = NewsletterSubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        _, created = NewsletterSubscriber.objects.get_or_create(email=email)
        return Response(
            {
                "message": (
                    "Subscribed successfully."
                    if created
                    else "This email is already subscribed."
                )
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
