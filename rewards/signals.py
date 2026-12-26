from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from waste.models import PickupRequest

from .models import TransactionHistory, UserWallet


@receiver(post_save, sender=PickupRequest)
def calculate_rewards_on_collection(sender, instance, created, **kwargs):
    if created or instance.status != "COLLECTED":
        return
    weight = instance.actual_weight or instance.estimated_weight
    points_earned = int(weight * instance.category.points_multiplier)
    carbon_saved = float(weight * instance.category.carbon_multiplier)
    with transaction.atomic():
        wallet, _ = UserWallet.objects.get_or_create(user=instance.user)
        wallet = UserWallet.objects.select_for_update().get(pk=wallet.pk)
        # get_or_create + the unique constraint make crediting idempotent:
        # re-saving a collected pickup never credits twice.
        _, txn_created = TransactionHistory.objects.get_or_create(
            pickup_request=instance,
            transaction_type="EARNED",
            defaults={
                "wallet": wallet,
                "points": points_earned,
                "description": (
                    f"Earned {points_earned} points from "
                    f"{instance.category.name} recycling ({weight} KG)."
                ),
            },
        )
        if txn_created:
            wallet.total_points += points_earned
            wallet.current_points += points_earned
            wallet.total_carbon_saved += carbon_saved
            wallet.save(
                update_fields=[
                    "total_points",
                    "current_points",
                    "total_carbon_saved",
                    "updated_at",
                ]
            )
