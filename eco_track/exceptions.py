"""DRF exception handler: malformed ids are 404 JSON, never 500 HTML."""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        return response
    if isinstance(exc, (DjangoValidationError, ValueError)):
        text = str(exc)
        # ORM id-cast failures (bad UUID / non-integer pk in the URL).
        if "not a valid UUID" in text or "invalid literal for int" in text:
            return Response(
                {"error": "Not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if isinstance(exc, DjangoValidationError):
            return Response(
                {"error": text}, status=status.HTTP_400_BAD_REQUEST
            )
    return None
