import os
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
from django.core.asgi import get_asgi_application
import producao.routing

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "monitor_linha.settings")

application = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": AuthMiddlewareStack(
        URLRouter(producao.routing.websocket_urlpatterns)
    ),
})
