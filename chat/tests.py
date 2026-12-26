"""WebSocket chat must require a valid JWT for a pickup participant."""
from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from rest_framework_simplejwt.tokens import RefreshToken

from waste.models import PickupRequest, WasteCategory

from eco_track.asgi import application

User = get_user_model()


class ChatConsumerAuthTests(TransactionTestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email="chat-customer@example.com", password="test-password-123",
            first_name="Chat", last_name="Customer", role="USER",
        )
        self.recycler = User.objects.create_user(
            email="chat-recycler@example.com", password="test-password-123",
            first_name="Chat", last_name="Recycler", role="RECYCLER",
            is_verified_recycler=True,
        )
        self.outsider = User.objects.create_user(
            email="chat-outsider@example.com", password="test-password-123",
            first_name="Out", last_name="Sider", role="USER",
        )
        category, _ = WasteCategory.objects.get_or_create(name="Plastic", defaults={"points_multiplier": 10, "carbon_multiplier": 1.5})
        self.pickup = PickupRequest.objects.create(
            user=self.customer, recycler=self.recycler, category=category,
            estimated_weight=3, pickup_address="Dhaka", status="ACCEPTED",
        )

    def _scenario(self, path, subprotocols=None, send_message=None):
        async def run():
            communicator = WebsocketCommunicator(
                application, path, subprotocols=subprotocols or [],
                headers=[(b"origin", b"http://localhost")],
            )
            connected, _ = await communicator.connect()
            message = None
            if connected and send_message:
                await communicator.send_json_to({"message": send_message})
                message = await communicator.receive_json_from()
            await communicator.disconnect()
            return connected, message

        return async_to_sync(run)()

    def test_bare_user_id_is_rejected(self):
        connected, _ = self._scenario(
            f"/ws/chat/{self.pickup.id}/?user_id={self.customer.id}"
        )
        self.assertFalse(connected)

    def test_participant_with_jwt_can_chat(self):
        token = str(RefreshToken.for_user(self.customer).access_token)
        connected, message = self._scenario(
            f"/ws/chat/{self.pickup.id}/?user_id={self.customer.id}",
            subprotocols=["ecotrack-jwt", token],
            send_message="Hello recycler",
        )
        self.assertTrue(connected)
        self.assertEqual(message["type"], "chat.message")
        self.assertEqual(message["message"]["text"], "Hello recycler")
        self.assertEqual(message["message"]["sender_id"], str(self.customer.id))
        self.assertEqual(message["room_id"], str(self.pickup.id))

    def test_outsider_with_jwt_is_rejected(self):
        token = str(RefreshToken.for_user(self.outsider).access_token)
        connected, _ = self._scenario(f"/ws/chat/{self.pickup.id}/?token={token}")
        self.assertFalse(connected)


class ChatRoomListAndReadTests(TransactionTestCase):
    """Rooms API: last-message preview, unread counts, ordering, read."""

    def setUp(self):
        from rest_framework.test import APIClient

        self.customer = User.objects.create_user(
            email="rooms-customer@example.com", password="<redacted>",
            first_name="Room", last_name="Customer", role="USER",
        )
        self.recycler = User.objects.create_user(
            email="rooms-recycler@example.com", password="<redacted>",
            first_name="Room", last_name="Recycler", role="RECYCLER",
            is_verified_recycler=True,
        )
        self.outsider = User.objects.create_user(
            email="rooms-outsider@example.com", password="<redacted>",
            first_name="Out", last_name="Sider", role="USER",
        )
        category, _ = WasteCategory.objects.get_or_create(
            name="Plastic", defaults={"points_multiplier": 10, "carbon_multiplier": 1.5}
        )
        self.pickup = PickupRequest.objects.create(
            user=self.customer, recycler=self.recycler, category=category,
            estimated_weight=3, pickup_address="Dhaka", status="ACCEPTED",
        )
        self.pickup2 = PickupRequest.objects.create(
            user=self.customer, recycler=self.recycler, category=category,
            estimated_weight=2, pickup_address="Dhaka", status="COLLECTED",
        )
        from chat.models import ChatMessage

        ChatMessage.objects.create(
            pickup_request=self.pickup, sender=self.recycler,
            message="I am on my way",
        )
        ChatMessage.objects.create(
            pickup_request=self.pickup, sender=self.recycler,
            message="Gate number please?",
        )
        ChatMessage.objects.create(
            pickup_request=self.pickup2, sender=self.customer,
            message="Thanks for collecting",
        )
        self.client = APIClient()

    def _rooms(self, user):
        self.client.force_authenticate(user=user)
        res = self.client.get("/api/v1/chat/rooms/")
        self.assertEqual(res.status_code, 200)
        return res.json()

    def test_rooms_preview_unread_and_ordering(self):
        rooms = self._rooms(self.customer)
        self.assertEqual(len(rooms), 2)
        # Most recent activity first: pickup2's message was created last.
        self.assertEqual(rooms[0]["id"], str(self.pickup2.id))
        self.assertEqual(rooms[0]["unread_count"], 0)  # own message
        self.assertEqual(rooms[0]["last_message"]["text"], "Thanks for collecting")
        self.assertEqual(rooms[1]["id"], str(self.pickup.id))
        self.assertEqual(rooms[1]["unread_count"], 2)
        self.assertEqual(rooms[1]["last_message"]["text"], "Gate number please?")
        self.assertEqual(
            rooms[1]["last_message"]["sender_id"], str(self.recycler.id)
        )
        self.assertEqual(rooms[1]["partner"]["name"], "Room Recycler")
        self.assertEqual(rooms[1]["partner"]["role"], "RECYCLER")

    def test_unread_is_per_user(self):
        rooms = self._rooms(self.recycler)
        by_id = {r["id"]: r for r in rooms}
        self.assertEqual(by_id[str(self.pickup.id)]["unread_count"], 0)
        self.assertEqual(by_id[str(self.pickup2.id)]["unread_count"], 1)

    def test_mark_read_resets_unread(self):
        self.client.force_authenticate(user=self.customer)
        res = self.client.post(f"/api/v1/chat/rooms/{self.pickup.id}/read/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["marked"], 2)
        rooms = self._rooms(self.customer)
        by_id = {r["id"]: r for r in rooms}
        self.assertEqual(by_id[str(self.pickup.id)]["unread_count"], 0)
        self.assertIsNotNone(by_id[str(self.pickup.id)]["last_message"]["read_at"])

    def test_outsider_sees_no_rooms_and_cannot_mark_read(self):
        self.assertEqual(self._rooms(self.outsider), [])
        self.client.force_authenticate(user=self.outsider)
        res = self.client.post(f"/api/v1/chat/rooms/{self.pickup.id}/read/")
        self.assertEqual(res.status_code, 403)
        res = self.client.get(f"/api/v1/pickups/{self.pickup.id}/messages/")
        self.assertEqual(res.status_code, 403)


class UserEventsFanoutTests(TransactionTestCase):
    """A message sent in a room reaches the recipient's user stream."""

    def setUp(self):
        self.customer = User.objects.create_user(
            email="events-customer@example.com", password="<redacted>",
            first_name="Event", last_name="Customer", role="USER",
        )
        self.recycler = User.objects.create_user(
            email="events-recycler@example.com", password="<redacted>",
            first_name="Event", last_name="Recycler", role="RECYCLER",
            is_verified_recycler=True,
        )
        category, _ = WasteCategory.objects.get_or_create(
            name="Plastic", defaults={"points_multiplier": 10, "carbon_multiplier": 1.5}
        )
        self.pickup = PickupRequest.objects.create(
            user=self.customer, recycler=self.recycler, category=category,
            estimated_weight=3, pickup_address="Dhaka", status="ACCEPTED",
        )

    def test_message_reaches_recipient_user_stream_with_unread(self):
        customer_token = str(RefreshToken.for_user(self.customer).access_token)
        recycler_token = str(RefreshToken.for_user(self.recycler).access_token)

        async def run():
            events_ws = WebsocketCommunicator(
                application, "/ws/events/",
                subprotocols=["ecotrack-jwt", recycler_token],
                headers=[(b"origin", b"http://localhost")],
            )
            connected, _ = await events_ws.connect()
            self.assertTrue(connected)
            room_ws = WebsocketCommunicator(
                application, f"/ws/chat/{self.pickup.id}/",
                subprotocols=["ecotrack-jwt", customer_token],
                headers=[(b"origin", b"http://localhost")],
            )
            connected, _ = await room_ws.connect()
            self.assertTrue(connected)
            await room_ws.send_json_to({"message": "Please come at 5pm"})
            event = await events_ws.receive_json_from(timeout=5)
            await room_ws.disconnect()
            await events_ws.disconnect()
            return event

        event = async_to_sync(run)()
        self.assertEqual(event["type"], "chat.message")
        self.assertEqual(event["room_id"], str(self.pickup.id))
        self.assertEqual(event["message"]["text"], "Please come at 5pm")
        self.assertEqual(event["unread_count"], 1)

    def test_events_stream_rejects_bare_user_id(self):
        async def run():
            ws = WebsocketCommunicator(
                application, f"/ws/events/?user_id={self.customer.id}",
                headers=[(b"origin", b"http://localhost")],
            )
            connected, _ = await ws.connect()
            await ws.disconnect()
            return connected

        self.assertFalse(async_to_sync(run)())

    def test_read_receipt_reaches_sender_user_stream(self):
        from chat.models import ChatMessage

        ChatMessage.objects.create(
            pickup_request=self.pickup, sender=self.customer, message="Hello"
        )
        customer_token = str(RefreshToken.for_user(self.customer).access_token)
        recycler_token = str(RefreshToken.for_user(self.recycler).access_token)

        async def run():
            events_ws = WebsocketCommunicator(
                application, "/ws/events/",
                subprotocols=["ecotrack-jwt", customer_token],
                headers=[(b"origin", b"http://localhost")],
            )
            connected, _ = await events_ws.connect()
            self.assertTrue(connected)
            room_ws = WebsocketCommunicator(
                application, f"/ws/chat/{self.pickup.id}/",
                subprotocols=["ecotrack-jwt", recycler_token],
                headers=[(b"origin", b"http://localhost")],
            )
            connected, _ = await room_ws.connect()
            self.assertTrue(connected)
            await room_ws.send_json_to({"type": "read"})
            event = await events_ws.receive_json_from(timeout=5)
            await room_ws.disconnect()
            await events_ws.disconnect()
            return event

        event = async_to_sync(run)()
        self.assertEqual(event["type"], "chat.read")
        self.assertEqual(event["reader_id"], str(self.recycler.id))
        self.assertEqual(event["marked"], 1)
