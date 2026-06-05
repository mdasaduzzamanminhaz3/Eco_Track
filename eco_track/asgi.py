"""
ASGI config for eco_track project.
"""

import os
from django.core.asgi import get_asgi_application

# 🛠️ পরিবর্তন ১: ইম্পোর্ট ও অন্য সব লজিকের আগেই সেটিংস পাথ ক্যাপিটাল লেটারে সেট করা হলো
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.settings')

# জ্যাঙ্গো অ্যাপ ইনিশিয়ালাইজ করা (এটি প্রোটোকল রাউটারের আগে হওয়া জরুরি)
django_asgi_app = get_asgi_application()

# এরপর চ্যানেলস মডিউল ও রাউটিং ইম্পোর্ট করতে হবে
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
import chat.routing 

# Separating HTTP and WebSocket routing
application = ProtocolTypeRouter({
    # 🛠️ পরিবর্তন ২: ইনিশিয়ালাইজড অ্যাসাইনড ভ্যারিয়েবলটি পাস করা হলো
    "http": django_asgi_app,
    
    "websocket": AuthMiddlewareStack(
        URLRouter(
            chat.routing.websocket_urlpatterns
        )
    ),
})