"""Real-time chat event fan-out.

Two channel layers of delivery:

* Room group ``chat_<pickup_id>`` — everyone currently viewing that
  conversation (message append, typing, read receipts).
* Per-user group ``user_<user_id>`` — every signed-in client of that user,
  wherever they are in the app. This is what makes the chat list, unread
  badges and toasts update live without a page change; previously only an
  open conversation received anything, so new messages were invisible
  until the user navigated away and back.

Event payloads sent to clients always carry a ``type`` discriminator:
``chat.message``, ``chat.read`` or ``chat.typing``.
"""
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

PREVIEW_LENGTH = 120


def user_group(user_id):
    return f"user_{user_id}"


def room_group(pickup_id):
    return f"chat_{pickup_id}"


def display_name(user):
    name = f"{user.first_name} {user.last_name}".strip()
    return name or user.email


def message_payload(message, *, unread_count=None):
    """Client-facing payload for a saved ChatMessage."""
    payload = {
        "type": "chat.message",
        "room_id": str(message.pickup_request_id),
        "message": {
            "id": str(message.id),
            "text": message.message[:PREVIEW_LENGTH],
            "sender_id": str(message.sender_id),
            "sender_name": display_name(message.sender),
            "created_at": message.created_at.isoformat(),
            "read_at": message.read_at.isoformat() if message.read_at else None,
        },
    }
    if unread_count is not None:
        payload["unread_count"] = unread_count
    return payload


def read_payload(pickup_id, reader_id, read_at, marked):
    return {
        "type": "chat.read",
        "room_id": str(pickup_id),
        "reader_id": str(reader_id),
        "read_at": read_at.isoformat() if read_at else None,
        "marked": marked,
    }


def typing_payload(pickup_id, sender_id, typing):
    return {
        "type": "chat.typing",
        "room_id": str(pickup_id),
        "sender_id": str(sender_id),
        "typing": bool(typing),
    }


async def _send(group, payload):
    layer = get_channel_layer()
    if layer is None:
        return
    await layer.group_send(group, {"type": "forward_event", "payload": payload})


async def notify_user(user_id, payload):
    await _send(user_group(user_id), payload)


async def notify_room(pickup_id, payload):
    await _send(room_group(pickup_id), payload)


def notify_user_sync(user_id, payload):
    """Sync variant for REST views (mark-read)."""
    async_to_sync(notify_user)(user_id, payload)


def notify_room_sync(pickup_id, payload):
    async_to_sync(notify_room)(pickup_id, payload)
