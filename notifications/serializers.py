from rest_framework import serializers
from .models import Notification

class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model= Notification
        fields = ['id','title','message','notification_type','pickup_request', 'chat_message', 'is_read', 'count', 'created_at', 'updated_at']