from django.contrib.auth import get_user_model
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from chat.models import ChatMessage
from waste.models import PickupRequest

from .models import Notification


@receiver(pre_save, sender=PickupRequest)
def _capture_old_status(sender, instance, **kwargs):
    if instance.pk:
        instance._old_status = (
            PickupRequest.objects.filter(pk=instance.pk)
            .values_list("status", flat=True)
            .first()
        )
    else:
        instance._old_status = None


@receiver(post_save, sender=PickupRequest)
def pickup_notification(sender, instance, created, **kwargs):
    if created:
        # Tell verified recyclers a new job is available.
        User = get_user_model()
        recyclers = User.objects.filter(
            role="RECYCLER", is_verified_recycler=True, is_active=True
        ).exclude(pk=instance.user_id)
        Notification.objects.bulk_create(
            [
                Notification(
                    user=recycler,
                    title="New pickup request",
                    message="A new waste pickup request is available near you.",
                    notification_type="NEW_REQUEST",
                    pickup_request=instance,
                )
                for recycler in recyclers
            ]
        )
        return

    old_status = getattr(instance, "_old_status", None)
    if old_status == instance.status:
        return  # not a transition — never duplicate notifications on re-save

    if instance.status == "ACCEPTED":
        Notification.objects.create(
            user=instance.user,
            title="Request Accepted",
            message="A recycler has accepted your request.",
            notification_type="REQUEST_ACCEPTED",
            pickup_request=instance,
        )
    elif instance.status == "COLLECTED":
        points = 0
        if instance.actual_weight and instance.category:
            points = int(instance.actual_weight * instance.category.points_multiplier)
        Notification.objects.create(
            user=instance.user,
            title="Points Earned",
            message=(
                f"You successfully recycled {instance.actual_weight} kg waste "
                f"and earned {points} points."
            ),
            notification_type="POINTS_EARNED",
            pickup_request=instance,
        )
    elif instance.status == "CANCELLED" and instance.recycler_id:
        Notification.objects.create(
            user=instance.recycler,
            title="Pickup Cancelled",
            message="The customer cancelled a pickup you had accepted.",
            notification_type="REQUEST_CANCELLED",
            pickup_request=instance,
        )


@receiver(post_save, sender=ChatMessage)
def chat_notification(sender, instance, created, **kwargs):
    if not created:
        return
    pickup = instance.pickup_request
    receiver_user = pickup.recycler if instance.sender_id == pickup.user_id else pickup.user
    if receiver_user is None or receiver_user.id == instance.sender_id:
        return
    # Coalesce: one unread notification per conversation, updated with
    # the latest preview + count instead of a new row per message.
    sender_name = (
        f"{instance.sender.first_name} {instance.sender.last_name}".strip()
        or "Someone"
    )
    preview = (instance.message or "").strip()[:80]
    existing = (
        Notification.objects.filter(
            user=receiver_user,
            notification_type="NEW_MESSAGE",
            pickup_request=pickup,
            is_read=False,
        )
        .order_by("-updated_at")
        .first()
    )
    if existing is not None:
        existing.count += 1
        existing.chat_message = instance
        existing.message = f"{existing.count} new messages from {sender_name}: {preview}"
        existing.save(update_fields=["count", "chat_message", "message", "updated_at"])
    else:
        Notification.objects.create(
            user=receiver_user,
            title="New Message",
            message=f"{sender_name}: {preview}",
            notification_type="NEW_MESSAGE",
            chat_message=instance,
            pickup_request=pickup,
        )
