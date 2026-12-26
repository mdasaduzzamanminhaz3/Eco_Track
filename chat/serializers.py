import uuid

from rest_framework import serializers

from .events import PREVIEW_LENGTH, display_name
from .models import ChatMessage


class ChatMessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.SerializerMethodField()

    class Meta:
        model = ChatMessage
        fields = [
            "id",
            "pickup_request",
            "sender",
            "sender_name",
            "message",
            "is_read",
            "read_at",
            "created_at",
        ]

    def get_sender_name(self, obj):
        return display_name(obj.sender)


def _avatar_url(user, request):
    profile = getattr(user, "profile", None)
    pic = getattr(profile, "profile_pic", None) if profile else None
    if not pic:
        return None
    try:
        url = pic.url
    except ValueError:
        return None
    return request.build_absolute_uri(url) if request else url


class ChatRoomSerializer(serializers.Serializer):
    """One chat-list row: partner, last message, unread count.

    Expects pickup objects annotated by ChatRoomListView with
    ``last_message_*`` and ``unread_count`` attributes.
    """

    id = serializers.UUIDField()
    status = serializers.CharField()
    partner = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.IntegerField()
    updated_at = serializers.SerializerMethodField()

    def _partner(self, pickup):
        user = self.context["request"].user
        return pickup.recycler if pickup.user_id == user.id else pickup.user

    def get_partner(self, pickup):
        partner = self._partner(pickup)
        if partner is None:
            return None
        return {
            "id": str(partner.id),
            "name": display_name(partner),
            "role": partner.role,
            "avatar": _avatar_url(partner, self.context.get("request")),
        }

    def get_last_message(self, pickup):
        if not getattr(pickup, "last_message_id", None):
            return None
        return {
            "id": str(uuid.UUID(str(pickup.last_message_id))),
            "text": (pickup.last_message_text or "")[:PREVIEW_LENGTH],
            "sender_id": str(uuid.UUID(str(pickup.last_message_sender_id))),
            "created_at": pickup.last_message_at.isoformat(),
            "read_at": (
                pickup.last_message_read_at.isoformat()
                if pickup.last_message_read_at
                else None
            ),
        }

    def get_updated_at(self, pickup):
        moment = getattr(pickup, "last_message_at", None) or pickup.updated_at
        return moment.isoformat()
