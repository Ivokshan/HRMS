from rest_framework import status
from rest_framework.response import Response


def flatten_message(detail):
    if isinstance(detail, dict):
        parts = []
        for field, value in detail.items():
            message = flatten_message(value)
            if field == "non_field_errors":
                parts.append(message)
            else:
                parts.append(f"{field}: {message}")
        return "; ".join(part for part in parts if part)

    if isinstance(detail, list):
        return "; ".join(flatten_message(item) for item in detail if item)

    return str(detail)


def build_success_response(message, payload=None, status_code=status.HTTP_200_OK):
    response = {
        "success": True,
        "error": False,
        "message": message,
    }
    if payload is not None:
        response["data"] = payload
    return Response(response, status=status_code)


def build_error_response(message, status_code=status.HTTP_400_BAD_REQUEST):
    return Response(
        {
            "success": False,
            "error": True,
            "message": flatten_message(message),
        },
        status=status_code,
    )


def build_forbidden_response(message):
    return build_error_response(message, status_code=status.HTTP_403_FORBIDDEN)


def get_lookup_value(request, *keys):
    search_keys = keys or ("id",)
    for key in search_keys:
        value = request.data.get(key) or request.query_params.get(key)
        if value not in [None, ""]:
            return value
    return None
