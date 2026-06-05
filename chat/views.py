from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.shortcuts import get_object_or_404
from waste.models import PickupRequest
from .models import ChatMessage
from .serializers import ChatMessageSerializer

class ChatHistoryView(APIView):
    permission_classes = [IsAuthenticated] # শুধুমাত্র লগড-ইন ইউজাররা চ্যাট দেখতে পাবে

    def get(self, request, pickup_id):
        # ১. প্রথমে পিকআপ রিকোয়েস্টটি ডাটাবেজে আছে কি না চেক করবে
        pickup = get_object_or_404(PickupRequest, id=pickup_id)
        
        # 🔐 ২. সিকিউরিটি চেক: রিকোয়েস্টের কাস্টমার বা অ্যাসাইনড রিসাইক্লার ছাড়া অন্য কেউ চ্যাট দেখতে পারবে না
        if pickup.user != request.user and pickup.recycler != request.user:
            return Response(
                {"detail": "You do not have permission to view this chat."}, 
                status=status.HTTP_403_FORBIDDEN
            )
        
        # ৩. ওই পিকআপের আন্ডারে থাকা সব মেসেজ টাইম অনুযায়ী সিরিয়ালি নিয়ে আসা
        messages = ChatMessage.objects.filter(pickup_request=pickup).order_by('created_at')
        
        # ৪. সিরিয়ালাইজ করে ফ্রন্টএন্ডে পাঠানো
        serializer = ChatMessageSerializer(messages, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)