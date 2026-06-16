from django.shortcuts import render
from rest_framework import viewsets,permissions,status
from .serializers import NotificationSerializer
from .models import Notification
from rest_framework.decorators import action
from rest_framework.response import Response
# Create your views here.

class NotificationViewSet(viewsets.ModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes =[permissions.IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).order_by('-created_at')
    
    @action(detail=True, methods=['patch'])
    def mark_as_read(self,request,pk=None):
        notification = self.get_object()
        notification.is_read = True
        notification.save()
        return Response({'status':'Notification marked as read'},status=status.HTTP_200_OK)
    
    @action(detail=False,methods=['patch'])
    def mark_all_as_read(self,request):
        Notification.objects.filter(user=self.request.user, is_read=False).update(is_read=True)
        return Response({'status':'All notifications marked as read'}, status=status.HTTP_200_OK)
    