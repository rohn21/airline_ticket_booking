from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import AccessToken


@database_sync_to_async
def get_user_from_token(raw_token: str):
    """Validate a SimpleJWT access token and return the active User or AnonymousUser."""
    if not raw_token:
        return AnonymousUser()

    try:
        validated_token = AccessToken(raw_token)
        user_id = validated_token.get("user_id")
        if not user_id:
            return AnonymousUser()
        User = get_user_model()
        return User.objects.get(id=user_id, is_active=True)
    except (InvalidToken, TokenError, Exception):
        return AnonymousUser()


def _extract_token_from_scope(scope) -> str:
    """Extract JWT bearer token from query string (?token=...) or Authorization header."""
    query_string = scope.get("query_string", b"").decode("utf-8", errors="ignore")
    if query_string:
        params = parse_qs(query_string)
        token_list = params.get("token")
        if token_list and token_list[0]:
            return token_list[0].strip()

    for header_name, header_value in scope.get("headers", []):
        if header_name.lower() == b"authorization":
            auth_header = header_value.decode("utf-8", errors="ignore").strip()
            if auth_header.lower().startswith("bearer "):
                return auth_header[7:].strip()
    return ""


class JWTAuthMiddleware(BaseMiddleware):
    """ASGI middleware that authenticates WebSocket connections via SimpleJWT."""

    async def __call__(self, scope, receive, send):
        token = _extract_token_from_scope(scope)
        scope["user"] = await get_user_from_token(token)
        return await super().__call__(scope, receive, send)


def JWTAuthMiddlewareStack(inner):
    return JWTAuthMiddleware(inner)
