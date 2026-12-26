from django.http import JsonResponse


def api_root_views(request):
    """Simple health/root endpoint (also used by platform healthchecks)."""
    return JsonResponse({"status": "ok", "service": "EcoTrack API", "version": "v1"})
