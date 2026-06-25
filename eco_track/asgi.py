"""
ASGI config for eco_track project.
"""

import os
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'eco_track.settings')


django_asgi_app = get_asgi_application()

# এরপর চ্যানেলস মডিউল ও রাউটিং ইম্পোর্ট করতে হবে
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
from channels.security.websocket import AllowedHostsOriginValidator
import chat.routing 

# Separating HTTP and WebSocket routing
application = ProtocolTypeRouter({
    "http": django_asgi_app,
    
    "websocket":AllowedHostsOriginValidator(
      AuthMiddlewareStack(
        URLRouter(
            chat.routing.websocket_urlpatterns
        )
      )
    ),
})