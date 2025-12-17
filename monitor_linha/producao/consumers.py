# producao/consumers.py
import json
from channels.generic.websocket import AsyncWebsocketConsumer

class ParadasConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        await self.channel_layer.group_add("paradas", self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard("paradas", self.channel_name)

    async def send_update(self, event):
        await self.send(text_data=json.dumps(event["data"]))
