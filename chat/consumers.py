import json
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from waste.models import PickupRequest

from . import events
from .models import ChatMessage

MAX_MESSAGE_LENGTH = 2000


class JWTAuthMixin:
    """Shared JWT authentication for chat sockets.

    The client must present a valid JWT access token, either as the
    ``ecotrack-jwt`` WebSocket subprotocol or as a ``?token=`` query
    parameter. A bare ``user_id`` is never trusted; if one is supplied it
    must match the token's user.
    """

    async def authenticate(self):
        query = parse_qs(self.scope.get("query_string", b"").decode("utf-8"))
        subprotocols = self.scope.get("subprotocols") or []
        token = None
        if "ecotrack-jwt" in subprotocols:
            index = subprotocols.index("ecotrack-jwt")
            if index + 1 < len(subprotocols):
                token = subprotocols[index + 1]
        if not token:
            token = query.get("token", [None])[0]

        user = await self._authenticate(token)
        claimed_user_id = query.get("user_id", [None])[0]
        if user is None or (
            claimed_user_id and str(user.id) != str(claimed_user_id)
        ):
            return None
        self._subprotocols = subprotocols
        return user

    async def accept_authed(self):
        await self.accept(
            subprotocol=(
                "ecotrack-jwt" if "ecotrack-jwt" in self._subprotocols else None
            )
        )

    async def forward_event(self, event):
        await self.send(text_data=json.dumps(event["payload"]))

    @database_sync_to_async
    def _authenticate(self, token):
        if not token:
            return None
        try:
            access = AccessToken(token)
        except TokenError:
            return None
        user_id = access.get("user_id")
        if not user_id:
            return None
        User = get_user_model()
        return User.objects.filter(id=user_id, is_active=True).first()


class UserEventsConsumer(JWTAuthMixin, AsyncWebsocketConsumer):
    """Per-user event stream (``ws/events/``).

    One socket per signed-in client, connected for the whole session —
    not just while a conversation is open. Receives ``chat.message`` /
    ``chat.read`` / ``chat.typing`` events for every room the user is in,
    which drives the live chat list, unread badges and toasts.
    """

    async def connect(self):
        self.user = await self.authenticate()
        if self.user is None:
            await self.close(code=4403)
            return
        self.group_name = events.user_group(self.user.id)
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept_authed()

    async def disconnect(self, close_code):
        if getattr(self, "group_name", None):
            await self.channel_layer.group_discard(
                self.group_name, self.channel_name
            )

    async def receive(self, text_data):
        # The stream is server -> client; ignore anything sent to it
        # (clients may send pings to keep proxies from idling it out).
        return


class ChatConsumer(JWTAuthMixin, AsyncWebsocketConsumer):
    """Authenticated chat for one pickup (``ws/chat/<pickup_id>/``)."""

    async def connect(self):
        self.pickup_id = self.scope["url_route"]["kwargs"].get("pickup_id", "")
        self.room_group_name = events.room_group(self.pickup_id)
        self.user = await self.authenticate()
        participants = (
            await self._participants(self.pickup_id) if self.user else None
        )
        if (
            self.user is None
            or participants is None
            or self.user.id not in participants
        ):
            await self.close(code=4403)
            return
        self.other_id = next(pid for pid in participants if pid != self.user.id)
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept_authed()

    async def disconnect(self, close_code):
        if getattr(self, "room_group_name", None) and getattr(self, "user", None):
            await self.channel_layer.group_discard(
                self.room_group_name, self.channel_name
            )

    async def receive(self, text_data):
        if getattr(self, "user", None) is None:
            return
        try:
            data = json.loads(text_data)
        except (TypeError, ValueError):
            return
        if not isinstance(data, dict):
            return

        if "typing" in data:
            payload = events.typing_payload(
                self.pickup_id, self.user.id, data["typing"]
            )
            await events.notify_room(self.pickup_id, payload)
            # Also reach the partner's chat list ("typing…" preview) even
            # when they are not inside this conversation.
            await events.notify_user(self.other_id, payload)
            return

        if data.get("type") == "read":
            await self._mark_read_and_notify()
            return

        message = str(data.get("message", "")).strip()[:MAX_MESSAGE_LENGTH]
        if not message:
            return
        saved, recipient_unread = await self._save_message(message)
        if saved is None:
            return
        payload = events.message_payload(saved)
        # Echo the client's optimistic id so it can reconcile its bubble.
        client_id = data.get("client_id")
        if client_id:
            payload["message"]["client_id"] = str(client_id)[:64]
        await events.notify_room(self.pickup_id, payload)
        # Fan out to both participants' personal streams: the recipient
        # gets the authoritative unread count for this room (badge +
        # bold list row), the sender's other devices stay in sync.
        await events.notify_user(
            self.other_id,
            events.message_payload(saved, unread_count=recipient_unread),
        )
        await events.notify_user(self.user.id, payload)

    async def _mark_read_and_notify(self):
        read_at, marked = await self._mark_read()
        if not marked:
            return
        payload = events.read_payload(self.pickup_id, self.user.id, read_at, marked)
        await events.notify_room(self.pickup_id, payload)
        await events.notify_user(self.other_id, payload)
        await events.notify_user(self.user.id, payload)

    @database_sync_to_async
    def _participants(self, pickup_id):
        try:
            pickup = PickupRequest.objects.get(id=pickup_id)
        except (PickupRequest.DoesNotExist, ValueError):
            return None
        if pickup.status not in ("ACCEPTED", "COLLECTED"):
            return None
        if not pickup.recycler_id:
            return None
        return (pickup.user_id, pickup.recycler_id)

    @database_sync_to_async
    def _save_message(self, message):
        try:
            pickup = PickupRequest.objects.get(id=self.pickup_id)
        except (PickupRequest.DoesNotExist, ValueError):
            return None, 0
        saved = ChatMessage.objects.create(
            pickup_request=pickup, sender=self.user, message=message
        )
        # Unread for the recipient = messages from me they have not read.
        recipient_unread = ChatMessage.objects.filter(
            pickup_request=pickup,
            sender_id=self.user.id,
            read_at__isnull=True,
        ).count()
        return saved, recipient_unread

    @database_sync_to_async
    def _mark_read(self):
        now = timezone.now()
        marked = (
            ChatMessage.objects.filter(
                pickup_request_id=self.pickup_id, read_at__isnull=True
            )
            .exclude(sender_id=self.user.id)
            .update(read_at=now, is_read=True)
        )
        return now, marked
