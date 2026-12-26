from django.db.models import Count, F, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from waste.models import PickupRequest

from . import events
from .models import ChatMessage
from .serializers import ChatMessageSerializer, ChatRoomSerializer

CHAT_STATUSES = ("ACCEPTED", "COLLECTED")


def _participant_pickup(request, pickup_id):
    pickup = get_object_or_404(
        PickupRequest.objects.select_related("user", "recycler"), id=pickup_id
    )
    if request.user.id not in (pickup.user_id, pickup.recycler_id):
        return None
    return pickup


class ChatRoomListView(APIView):
    """Chat list rows for the requesting user, newest activity first.

    One query: last message via subqueries, unread via a filtered
    aggregate — no per-room queries regardless of list size.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        last = ChatMessage.objects.filter(
            pickup_request=OuterRef("pk")
        ).order_by("-created_at", "-id")
        rooms = (
            PickupRequest.objects.filter(
                Q(user=user) | Q(recycler=user),
                status__in=CHAT_STATUSES,
                recycler__isnull=False,
            )
            .select_related("user__profile", "recycler__profile")
            .annotate(
                last_message_id=Subquery(last.values("id")[:1]),
                last_message_text=Subquery(last.values("message")[:1]),
                last_message_sender_id=Subquery(last.values("sender_id")[:1]),
                last_message_at=Subquery(last.values("created_at")[:1]),
                last_message_read_at=Subquery(last.values("read_at")[:1]),
                unread_count=Count(
                    "chat_messages",
                    filter=Q(
                        chat_messages__read_at__isnull=True,
                    )
                    & ~Q(chat_messages__sender=user),
                ),
            )
            .order_by(F("last_message_at").desc(nulls_last=True), "-updated_at")
        )
        serializer = ChatRoomSerializer(
            rooms, many=True, context={"request": request}
        )
        return Response(serializer.data)


class ChatHistoryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pickup_id):
        pickup = _participant_pickup(request, pickup_id)
        if pickup is None:
            return Response(
                {"detail": "You do not have permission to view this chat."},
                status=status.HTTP_403_FORBIDDEN,
            )
        messages = (
            ChatMessage.objects.filter(pickup_request=pickup)
            .select_related("sender")
            .order_by("created_at", "id")
        )
        return Response(ChatMessageSerializer(messages, many=True).data)


class ChatMarkReadView(APIView):
    """Mark every partner message in a room as read.

    Pushes a ``chat.read`` event to the partner (read ticks) and to the
    reader's own other devices (badge sync).
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, pickup_id):
        pickup = _participant_pickup(request, pickup_id)
        if pickup is None:
            return Response(
                {"detail": "You do not have permission to view this chat."},
                status=status.HTTP_403_FORBIDDEN,
            )
        now = timezone.now()
        marked = (
            ChatMessage.objects.filter(
                pickup_request=pickup, read_at__isnull=True
            )
            .exclude(sender=request.user)
            .update(read_at=now, is_read=True)
        )
        if marked:
            payload = events.read_payload(pickup.id, request.user.id, now, marked)
            other_id = (
                pickup.recycler_id
                if pickup.user_id == request.user.id
                else pickup.user_id
            )
            events.notify_room_sync(pickup.id, payload)
            if other_id:
                events.notify_user_sync(other_id, payload)
            events.notify_user_sync(request.user.id, payload)
        return Response(
            {"room_id": str(pickup.id), "marked": marked, "unread_count": 0}
        )
