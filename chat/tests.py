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
        self.assertEqual(message["message"], "Hello recycler")
        self.assertEqual(message["sender_id"], str(self.customer.id))

    def test_outsider_with_jwt_is_rejected(self):
        token = str(RefreshToken.for_user(self.outsider).access_token)
        connected, _ = self._scenario(f"/ws/chat/{self.pickup.id}/?token={token}")
        self.assertFalse(connected)
