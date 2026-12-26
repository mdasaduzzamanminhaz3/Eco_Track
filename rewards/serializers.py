from rest_framework import serializers

from users.serializers import CustomUserSerializer

from .models import TransactionHistory, UserWallet


class TransactionHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TransactionHistory
        fields = [
            "id",
            "transaction_type",
            "points",
            "description",
            "redemption_code",
            "created_at",
        ]


class UserWalletSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)
    # Only the most recent transactions are embedded; the full history
    # would grow forever.
    transactions = serializers.SerializerMethodField()

    class Meta:
        model = UserWallet
        fields = [
            "id",
            "user",
            "total_points",
            "current_points",
            "total_carbon_saved",
            "transactions",
            "updated_at",
        ]

    def get_transactions(self, obj):
        recent = obj.transactions.all()[:20]
        return TransactionHistorySerializer(recent, many=True).data


class LeaderboardSerializer(serializers.ModelSerializer):
    """Public leaderboard: display name and points only.

    Never expose email, phone or profile data here — this endpoint is
    reachable without authentication.
    """

    id = serializers.UUIDField(source="user.id", read_only=True)
    name = serializers.SerializerMethodField()

    class Meta:
        model = UserWallet
        fields = ["id", "name", "total_points", "total_carbon_saved"]

    def get_name(self, obj):
        full = f"{obj.user.first_name} {obj.user.last_name}".strip()
        return full or "Eco user"
