import logging
from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError, NotFound
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("common.exceptions")


def custom_exception_handler(exc, context):
    """
    Standardized DRF Exception Handler.
    Converts framework and domain exceptions into a consistent envelope:
    {
        "error": {
            "status_code": 400,
            "code": "ValidationError",
            "message": "...",
            "details": {...}
        },
        ...
    }
    Top-level fields from DRF are preserved to ensure zero breakage for legacy clients/tests.
    """
    # 1. Map Django exceptions to DRF exceptions if needed
    if isinstance(exc, DjangoValidationError):
        if hasattr(exc, "message_dict"):
            exc = DRFValidationError(detail=exc.message_dict)
        elif hasattr(exc, "messages"):
            exc = DRFValidationError(detail=exc.messages)
        else:
            exc = DRFValidationError(detail=str(exc))
    elif isinstance(exc, Http404):
        exc = NotFound(detail=str(exc))

    # 2. Let DRF handle standard API exceptions
    response = exception_handler(exc, context)

    if response is not None:
        view = context.get("view")
        view_name = view.__class__.__name__ if view else "UnknownView"

        error_code = exc.__class__.__name__
        if hasattr(exc, "get_codes"):
            codes = exc.get_codes()
            if isinstance(codes, str):
                error_code = codes.upper()

        message = "An error occurred while processing your request."
        if hasattr(exc, "detail"):
            if isinstance(exc.detail, str):
                message = exc.detail
            elif isinstance(exc.detail, dict) and "detail" in exc.detail:
                message = str(exc.detail["detail"])
            elif isinstance(exc.detail, list) and exc.detail:
                message = str(exc.detail[0])

        envelope = {
            "error": {
                "status_code": response.status_code,
                "code": error_code,
                "message": message,
                "details": response.data,
            }
        }

        # Keep original payload entries at top level for backwards compatibility
        if isinstance(response.data, dict):
            for k, v in response.data.items():
                if k not in envelope:
                    envelope[k] = v

        response.data = envelope
        return response

    # 3. Unhandled 500 exceptions
    logger.exception("Unhandled server exception in view %s: %s", context.get("view"), exc, exc_info=exc)

    return Response(
        {
            "error": {
                "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "code": "InternalServerError",
                "message": "An unexpected server error occurred. Please try again later.",
                "details": str(exc) if getattr(settings, "DEBUG", False) else {},
            }
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
