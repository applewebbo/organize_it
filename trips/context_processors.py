from django.db.models import Q

from suggestions.services import has_own_ai_key
from trips.models import Trip


def navigation(request):
    """Expose global navigation counts and active-trip links for the app shell.

    Provides ``nav_trips_count`` (desktop ``Trips (N)`` dock pill),
    ``nav_in_progress_trip`` (mobile ``Stops`` bottom-nav link), and
    ``nav_wizard_available`` (global ``New trip`` dropdown) in constant queries.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {
            "nav_trips_count": 0,
            "nav_in_progress_trip": None,
            "nav_wizard_available": False,
        }

    accessible_trips = (
        Trip.objects.filter(Q(author=user) | Q(collaborators=user))
        .exclude(status=Trip.Status.ARCHIVED)
        .filter(wizard_completed=True)
        .distinct()
    )
    nav_trips_count = accessible_trips.count()
    nav_in_progress_trip = (
        accessible_trips.filter(status=Trip.Status.IN_PROGRESS)
        .only("id", "title", "destination")
        .order_by("start_date", "pk")
        .first()
    )
    nav_wizard_available = getattr(request, "_wizard_available", None)
    if nav_wizard_available is None:
        nav_wizard_available = has_own_ai_key(user)
    return {
        "nav_trips_count": nav_trips_count,
        "nav_in_progress_trip": nav_in_progress_trip,
        "nav_wizard_available": nav_wizard_available,
    }
