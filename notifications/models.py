from django.db import models
from django.conf import settings
from waste.models import PickupRequest
from chat.models import ChatMessage
# Create your models here.
class Notification(models.Model):
    NOTIFICATION_TYPES = (
        ('NEW_REQUEST', 'New Request'),
        ('REQUEST_ACCEPTED', 'Request Accepted'),
        ('POINTS_EARNED', 'Points Earned'),
        ('NEW_MESSAGE', 'New Message'),
        ('REQUEST_CANCELLED', 'Request Cancelled'),
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=255)
    message = models.TextField()
    notification_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPES)
    pickup_request = models.ForeignKey(PickupRequest, on_delete=models.SET_NULL, null=True,blank=True)
    chat_message = models.ForeignKey(ChatMessage,on_delete=models.SET_NULL, null=True,blank=True)

    is_read = models.BooleanField(default=False)
    # Coalesced notifications (chat) bump count + updated_at instead of
    # creating a new row per message.
    count = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-created_at']
    def __str__(self):
        return f"{self.notification_type} for {self.user.email}"