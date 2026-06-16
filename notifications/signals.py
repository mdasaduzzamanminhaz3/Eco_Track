from django.db.models.signals import post_save
from django.dispatch import receiver
from waste.models import PickupRequest
from chat.models import ChatMessage
from .models import Notification

@receiver(post_save,sender=PickupRequest)
def pickup_notification(sender, instance, created, **kwargs):
    if not created:
        if instance.status =='ACCEPTED':
            Notification.objects.create(
                user= instance.user,
                title = "Request Accepted",
                message ="A recycler has accepted your request.",
                notification_type='PICKUP',
                pickup_request= instance

            )
        elif instance.status == 'COLLECTED':
           points = 0
           if instance.actual_weight and instance.category:
                points = int(instance.actual_weight * instance.category.points_multiplier)
            
           Notification.objects.create(
                user=instance.user,
                title='Points Earned',
                message=f"You successfully recycled {instance.actual_weight} kg waste! and earned {points} points.",
                notification_type='REWARD',
                pickup_request=instance
            )
@receiver(post_save, sender=ChatMessage)
def chat_notification(sender,instance,created, **kwargs):
    if created:
        receiver_user = instance.pickup_request.recycler if instance.sender == instance.pickup_request.user else instance.pickup_request.user
        Notification.objects.create(
            user=receiver_user,
            title="New Message",
            message =f"New message regarding Pickup #{str(instance.pickup_request.id)[:8]}",
            notification_type='CHAT',
            chat_message=instance,
            pickup_request=instance.pickup_request
        )