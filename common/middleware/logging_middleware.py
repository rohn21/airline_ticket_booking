import logging
import time
import uuid

logger = logging.getLogger("common.middleware.request_logger")


class RequestLoggingMiddleware:
    """
    Middleware that records HTTP request metadata, tracks execution latency,
    injects unique tracing request IDs (X-Request-ID), and calculates
    response time headers (X-Response-Time).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # 1. Tracing ID
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.request_id = request_id

        # 2. Timing
        start_time = time.perf_counter()

        response = self.get_response(request)

        duration_ms = (time.perf_counter() - start_time) * 1000.0

        # 3. Headers
        response["X-Request-ID"] = request_id
        response["X-Response-Time"] = f"{duration_ms:.2f}ms"

        # 4. Structured logging
        user = getattr(request, "user", None)
        user_repr = user.email if (user and user.is_authenticated) else "anonymous"

        logger.info(
            "[%s] %s %s -> %s (%.2fms) [user: %s]",
            request_id,
            request.method,
            request.get_full_path(),
            response.status_code,
            duration_ms,
            user_repr,
        )

        return response
