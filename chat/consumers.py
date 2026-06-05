import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import ChatMessage
from waste.models import PickupRequest
from urllib.parse import parse_qs

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        # 🎯 ১. রাউটিং প্যাথের নাম যাই হোক, ডাইনামিক আইডিটি নিরাপদে বের করা
        kwargs = self.scope['url_route']['kwargs']
        self.room_name = list(kwargs.values())[0] if kwargs else self.scope['url_route'].get('kwargs', {}).get('room_name', '')
        self.room_group_name = f'chat_{self.room_name}'

        # 🕵️‍♂️ ২. কুয়েরি স্ট্রিং থেকে user_id উদ্ধার করা
        query_string = self.scope.get('query_string', b'').decode('utf-8')
        query_params = parse_qs(query_string)
        user_id_str = query_params.get('user_id', [None])[0]

        # 🔍 ৩. ডাটাবেজ থেকে পিকআপ অবজেক্ট এবং পারমিশন চেক করা (প্যারামিটার অর্ডার ফিক্সড)
        is_allowed = await self.check_user_permission(user_id_str, self.room_name)

        if is_allowed:
            # ✅ পারমিশন ম্যাচ করলে কানেকশন এক্সেপ্ট করো
            await self.channel_layer.group_add(
                self.room_group_name,
                self.channel_name
            )
            await self.accept()
            print(f"🔹 WebSocket ACCEPTED: Room {self.room_name} for User {user_id_str}")
        else:
            # ❌ পারমিশন না মিললে কানেকশন রিজেক্ট করো
            print(f"🚨 WebSocket REJECTED: User {user_id_str} has no permission for Room {self.room_name}")
            await self.close()

    async def disconnect(self, close_code):
        # Leave the Redis Channel Group
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
        print(f"🔻 WebSocket DISCONNECTED: Room {self.room_name}")

    async def receive(self, text_data):
        data = json.loads(text_data)
        
        # 🕵️‍♂️ যদি এটি টাইপিং সিগন্যাল হয়
        if 'typing' in data:
            query_string = self.scope.get('query_string', b'').decode()
            query_params = dict(qc.split('=') for qc in query_string.split('&') if '=' in qc)
            user_id = query_params.get('user_id', None)

            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'chat_typing',
                    'typing': data['typing'],
                    'sender_id': str(user_id)
                }
            )
            return # টাইপিং হলে এখানেই শেষ, নিচে মেসেজ সেভের কোডে যাবে না

        # 💬 সাধারণ টেক্সট মেসেজ সেভ ও ব্রডকাস্ট লজিক (আগের মতোই থাকবে)
        message = data.get('message', '')
        query_string = self.scope.get('query_string', b'').decode()
        query_params = dict(qc.split('=') for qc in query_string.split('&') if '=' in qc)
        user_id = query_params.get('user_id', None)
        
        user = await self.get_user_object(user_id)

        if user and message.strip():
            saved_msg = await self.save_message(user, message)
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'chat_message',
                    'id': str(saved_msg.id),
                    'message': message,
                    'sender_id': str(user.id),
                    'sender_email': user.email,
                    'sender_name': f"{user.first_name} {user.last_name}".strip() or user.email,
                    'time': saved_msg.created_at.strftime('%I:%M %p')
                }
            )
    async def chat_typing(self, event):
        await self.send(text_data=json.dumps({
            'typing': event['typing'],
            'sender_id': event['sender_id']
        }))
    # Groups থেকে আসা মেসেজ সরাসরি ফ্রন্টএন্ডে পুশ করা
    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            'id': event['id'],
            'message': event['message'],
            'sender_id': event['sender_id'],
            'sender_email': event['sender_email'],
            'sender_name': event['sender_name'],
            'time': event['time']
        }))

    @database_sync_to_async
    def save_message(self, user, message):
        # 🎯 এখানে self.pickup_id এর বদলে সঠিক ভ্যারিয়েবল self.room_name দেওয়া হলো
        pickup = PickupRequest.objects.get(id=self.room_name)
        return ChatMessage.objects.create(
            pickup_request=pickup,
            sender=user,
            message=message
        )

    @database_sync_to_async
    def check_user_permission(self, user_id, pickup_id):
        if not user_id:
            print("do not send  user_id from frontend")
            return False
        try:
            pickup = PickupRequest.objects.get(id=pickup_id)
            
            print(f"--- chat security debug ---")
            print(f"pickup id: {pickup_id}")
            print(f"pickup status(database): {pickup.status}")
            print(f"frontend user_id: {user_id}")
            print(f"pickup customer id: {pickup.user.id}")
            print(f"pickup recycler id: {pickup.recycler.id if pickup.recycler else 'None'}")
            print(f"-----------------------------------")

            # status check
            if pickup.status not in ['ACCEPTED', 'COLLECTED']:
                print("reject reason: pickup status not  ACCEPTED or COLLECTED !")
                return False
            
            # permission check: user_id must match either pickup's customer or recycler
            match_found = str(pickup.user.id) == str(user_id) or (pickup.recycler and str(pickup.recycler.id) == str(user_id))
            if not match_found:
                print("reject reason : user_id does not match pickup's customer or recycler!")
                
            return match_found
            
        except PickupRequest.DoesNotExist:
            print("reject reason : pickup request does not exist! on database")
            return False

    @database_sync_to_async
    def get_user_object(self, user_id):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        try:
            return User.objects.get(id=user_id)
        except User.DoesNotExist:
            return User.objects.first()