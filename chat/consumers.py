import json
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from waste.models import PickupRequest

from .models import ChatMessage

MAX_MESSAGE_LENGTH = 2000


class ChatConsumer(AsyncWebsocketConsumer):
    """
    Authenticated chat for one pickup.

    The client must present a valid JWT access token, either as the
    ``ecotrack-jwt`` WebSocket subprotocol or as a ``?token=`` query
    parameter. A bare ``user_id`` is never trusted.
    """

    async def connect(self):
        self.pickup_id = self.scope["url_route"]["kwargs"].get("pickup_id", "")
        self.room_group_name = f"chat_{self.pickup_id}"
        self.user = None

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
        if (
            user is None
            or (claimed_user_id and str(user.id) != str(claimed_user_id))
            or not await self._is_participant(user, self.pickup_id)
        ):
            await self.close(code=4403)
            return

        self.user = user
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        # Echo the negotiated subprotocol so browsers accept the socket.
        await self.accept(
            subprotocol="ecotrack-jwt" if "ecotrack-jwt" in subprotocols else None
        )

    async def disconnect(self, close_code):
        if getattr(self, "room_group_name", None):
            await self.channel_layer.group_discard(
                self.room_group_name, self.channel_name
            )

    async def receive(self, text_data):
        if self.user is None:
            return
        try:
            data = json.loads(text_data)
        except (TypeError, ValueError):
            return
        if not isinstance(data, dict):
            return

        if "typing" in data:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "chat_typing",
                    "typing": bool(data["typing"]),
                    "sender_id": str(self.user.id),
                },
            )
            return

        message = str(data.get("message", "")).strip()[:MAX_MESSAGE_LENGTH]
        if not message:
            return
        saved = await self._save_message(message)
        if saved is None:
            return
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "chat_message",
                "id": str(saved.id),
                "message": message,
                "sender_id": str(self.user.id),
                "sender_name": (
                    f"{self.user.first_name} {self.user.last_name}".strip()
                    or "Eco user"
                ),
                "time": saved.created_at.strftime("%I:%M %p"),
            },
        )

    async def chat_typing(self, event):
        await self.send(
            text_data=json.dumps(
                {"typing": event["typing"], "sender_id": event["sender_id"]}
            )
        )

    async def chat_message(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "id": event["id"],
                    "message": event["message"],
                    "sender_id": event["sender_id"],
                    "sender_name": event["sender_name"],
                    "time": event["time"],
                }
            )
        )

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

    @database_sync_to_async
    def _is_participant(self, user, pickup_id):
        try:
            pickup = PickupRequest.objects.get(id=pickup_id)
        except (PickupRequest.DoesNotExist, ValueError):
            return False
        if pickup.status not in ("ACCEPTED", "COLLECTED"):
            return False
        return user.id in (pickup.user_id, pickup.recycler_id)

    @database_sync_to_async
    def _save_message(self, message):
        try:
            pickup = PickupRequest.objects.get(id=self.pickup_id)
        except (PickupRequest.DoesNotExist, ValueError):
            return None
        return ChatMessage.objects.create(
            pickup_request=pickup, sender=self.user, message=message
        )
