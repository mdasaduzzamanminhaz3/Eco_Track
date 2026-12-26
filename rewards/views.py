import secrets

from django.db import transaction
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import TransactionHistory, UserWallet
from .serializers import LeaderboardSerializer, UserWalletSerializer

# One reward voucher costs this many Green Points.
REDEEM_COST_POINTS = 500


class RewardViewSet(viewsets.GenericViewSet):
    queryset = UserWallet.objects.select_related("user", "user__profile")
    serializer_class = UserWalletSerializer

    @action(detail=False, methods=["get"], url_path="my-wallet")
    def my_wallet(self, request):
        wallet, _ = UserWallet.objects.get_or_create(user=request.user)
        serializer = self.get_serializer(wallet)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(
        detail=False,
        methods=["get"],
        url_path="leaderboard",
        permission_classes=[permissions.AllowAny],
    )
    def leaderboard(self, request):
        """Global leaderboard (public, name + points only)."""
        top_wallets = (
            UserWallet.objects.select_related("user")
            .filter(total_points__gt=0)
            .exclude(user__email__iendswith="@example.com")
            .order_by("-total_points")[:10]
        )
        data = LeaderboardSerializer(top_wallets, many=True).data
        for index, entry in enumerate(data, start=1):
            entry["rank"] = index
        return Response(data, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="redeem")
    def redeem(self, request):
        """Redeem REDEEM_COST_POINTS for a voucher code, atomically."""
        with transaction.atomic():
            wallet, _ = UserWallet.objects.get_or_create(user=request.user)
            wallet = UserWallet.objects.select_for_update().get(pk=wallet.pk)
            if wallet.current_points < REDEEM_COST_POINTS:
                return Response(
                    {
                        "error": (
                            f"You need {REDEEM_COST_POINTS} points to redeem a voucher. "
                            f"Current balance: {wallet.current_points}."
                        ),
                        "current_points": wallet.current_points,
                        "redeem_cost": REDEEM_COST_POINTS,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            code = "ECO-" + secrets.token_hex(4).upper()
            while TransactionHistory.objects.filter(redemption_code=code).exists():
                code = "ECO-" + secrets.token_hex(4).upper()
            wallet.current_points -= REDEEM_COST_POINTS
            wallet.save(update_fields=["current_points", "updated_at"])
            txn = TransactionHistory.objects.create(
                wallet=wallet,
                transaction_type="REDEEMED",
                points=-REDEEM_COST_POINTS,
                description=f"Redeemed {REDEEM_COST_POINTS} points for a reward voucher.",
                redemption_code=code,
            )
        return Response(
            {
                "message": "Voucher redeemed successfully.",
                "redemption_code": txn.redemption_code,
                "points_spent": REDEEM_COST_POINTS,
                "current_points": wallet.current_points,
            },
            status=status.HTTP_201_CREATED,
        )
