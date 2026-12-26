from django.urls import path

from .views import ChatHistoryView, ChatMarkReadView, ChatRoomListView

urlpatterns = [
    # Chat list: partner + last message preview + unread count per room.
    path("chat/rooms/", ChatRoomListView.as_view(), name="chat-rooms"),
    path(
        "chat/rooms/<uuid:pickup_id>/read/",
        ChatMarkReadView.as_view(),
        name="chat-mark-read",
    ),
    path(
        "pickups/<uuid:pickup_id>/messages/",
        ChatHistoryView.as_view(),
        name="chat-history",
    ),
]
