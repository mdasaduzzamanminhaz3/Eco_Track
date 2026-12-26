from django.urls import path, include
from rest_framework.permissions import IsAdminUser
from rest_framework_nested import routers
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView
from waste.views import WasteCategoryViewSet, PickupRequestViewSet
from rewards.views import RewardViewSet
from notifications.views import NotificationViewSet
router = routers.DefaultRouter()

router.register(r'waste-categories', WasteCategoryViewSet, basename='waste-category')
router.register(r'pickups', PickupRequestViewSet, basename='pickup')
router.register(r'rewards', RewardViewSet, basename='reward')
router.register(r'notifications', NotificationViewSet, basename='notification')
urlpatterns = [

    path('', include(router.urls)),
    path('', include('chat.urls')), # চ্যাট অ্যাপের রাউটিং অন্তর্ভুক্ত করা হলো
    # djoser auth urls
    path('auth/', include('djoser.urls')),
    path('auth/', include('djoser.urls.jwt')),
    # API schema and documentation
    path('schema/', SpectacularAPIView.as_view(permission_classes=[IsAdminUser]), name='schema'),
    path('schema/docs/', SpectacularSwaggerView.as_view(url_name='schema', permission_classes=[IsAdminUser]), name='swagger-ui'),
    path('schema/redoc/', SpectacularRedocView.as_view(url_name='schema', permission_classes=[IsAdminUser]), name='redoc'),
]