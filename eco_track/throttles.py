from rest_framework.throttling import SimpleRateThrottle

# Stricter rate limit for credential endpoints (login, registration,
# password reset) to slow down brute-force / spam, without throttling
# normal authenticated use. Configured via DEFAULT_THROTTLE_RATES["auth"].
AUTH_PATH_MARKERS = (
    "/auth/jwt/create",
    "/auth/users/reset_password",
    "/auth/users/set_password",
)


class AuthRateThrottle(SimpleRateThrottle):
    scope = "auth"

    def get_cache_key(self, request, view):
        path = request.path or ""
        is_register = path.rstrip("/").endswith("/auth/users") and request.method == "POST"
        if is_register or any(marker in path for marker in AUTH_PATH_MARKERS):
            return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
        return None
