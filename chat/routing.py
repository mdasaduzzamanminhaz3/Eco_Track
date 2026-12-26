from django.urls import path, re_path

from . import consumers

websocket_urlpatterns = [
    # Per-user event stream: live chat list / unread badges / toasts.
    path("ws/events/", consumers.UserEventsConsumer.as_asgi()),
    # One conversation, keyed by the pickup request UUID.
    re_path(r"^ws/chat/(?P<pickup_id>[a-f0-9\-]+)/$", consumers.ChatConsumer.as_asgi()),
]
