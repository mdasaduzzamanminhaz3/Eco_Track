from django.urls import path
from .views import ChatHistoryView

urlpatterns = [
    # চ্যাট হিস্ট্রি ফেচ করার মেইন এন্ডপয়েন্ট
    path('pickups/<uuid:pickup_id>/messages/', ChatHistoryView.as_view(), name='chat-history'),
]