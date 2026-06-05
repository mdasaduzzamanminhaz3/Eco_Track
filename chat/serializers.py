from rest_framework import serializers
from .models import ChatMessage

class ChatMessageSerializer(serializers.ModelSerializer):
    # ফ্রন্টএন্ডে সহজে চেনার জন্য ইমেইল ও নাম রিড-অনলি হিসেবে পাস করছি
    sender_email = serializers.EmailField(source='sender.email', read_only=True)
    sender_name = serializers.SerializerMethodField()

    class Meta:
        model = ChatMessage
        fields = ['id', 'pickup_request', 'sender', 'sender_email', 'sender_name', 'message', 'created_at']

    def get_sender_name(self, obj):
        user = obj.sender
        return f"{user.first_name} {user.last_name}".strip() or user.email