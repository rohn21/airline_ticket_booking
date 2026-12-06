from django.core.cache import cache
from django.db import connection
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthCheckResponseSerializer(serializers.Serializer):
    status = serializers.CharField()
    checks = serializers.DictField(child=serializers.CharField())
    timestamp = serializers.DateTimeField()


class HealthCheckView(APIView):
    """
    Lightweight readiness/liveness probe verifying database and cache connectivity.
    """

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(
        summary="Health & Readiness Check",
        description="Checks PostgreSQL/SQLite database and Redis/LocMem cache connectivity.",
        responses={
            200: OpenApiResponse(response=HealthCheckResponseSerializer, description="Service healthy"),
            503: OpenApiResponse(response=HealthCheckResponseSerializer, description="Service degraded/unhealthy"),
        },
        tags=["Operations"],
    )
    def get(self, request):
        checks = {}
        healthy = True

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            checks["database"] = "ok"
        except Exception as exc:
            checks["database"] = f"error: {exc}"
            healthy = False

        try:
            cache.set("health:check", "ok", timeout=5)
            if cache.get("health:check") == "ok":
                checks["cache"] = "ok"
            else:
                checks["cache"] = "error: cache readback mismatch"
                healthy = False
        except Exception as exc:
            checks["cache"] = f"error: {exc}"
            healthy = False

        http_status = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(
            {
                "status": "healthy" if healthy else "unhealthy",
                "checks": checks,
                "timestamp": timezone.now().isoformat(),
            },
            status=http_status,
        )
