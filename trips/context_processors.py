from django.db.models import Q

from accounts.models import Profile, get_profile
from suggestions.services import has_own_ai_key
from trips.models import Trip

ACTIVE_TRIP_STATUSES = (
    Trip.Status.NOT_STARTED,
    Trip.Status.IMPENDING,
    Trip.Status.IN_PROGRESS,
)


def navigation(request):
    """Expose global navigation counts and active-trip links for the app shell.

    Provides ``nav_trips_count`` (desktop ``Trips (N)`` dock pill),
    ``nav_in_progress_trip``, ``nav_focus_trip`` (active/focus trip for mobile
    bottom-nav), ``nav_focus_trips`` (account popover fast switcher),
    ``nav_expenses_enabled``, and ``nav_wizard_available``.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {
            "nav_trips_count": 0,
            "nav_in_progress_trip": None,
            "nav_focus_trip": None,
            "nav_focus_trips": [],
            "nav_expenses_enabled": False,
            "nav_wizard_available": False,
        }

    accessible_trips = (
        Trip.objects.filter(Q(author=user) | Q(collaborators=user))
        .exclude(status=Trip.Status.ARCHIVED)
        .filter(wizard_completed=True)
        .distinct()
    )
    nav_trips_count = accessible_trips.count()
    active_trips = list(
        accessible_trips.filter(status__in=ACTIVE_TRIP_STATUSES)
        .only("id", "title", "destination", "status", "start_date")
        .order_by("start_date", "pk")
    )
    in_progress = next(
        (t for t in active_trips if t.status == Trip.Status.IN_PROGRESS), None
    )
    impending = next(
        (t for t in active_trips if t.status == Trip.Status.IMPENDING), None
    )
    not_started = next(
        (t for t in active_trips if t.status == Trip.Status.NOT_STARTED), None
    )
    auto_focus = in_progress or impending or not_started

    nav_focus_trip = auto_focus
    nav_expenses_enabled = False
    try:
        profile = get_profile(user)
        nav_expenses_enabled = profile.expenses_enabled
        if profile.fav_trip_id:
            selected = next(
                (t for t in active_trips if t.pk == profile.fav_trip_id), None
            )
            if selected is not None:
                nav_focus_trip = selected
    except Profile.DoesNotExist:
        pass

    nav_wizard_available = getattr(request, "_wizard_available", None)
    if nav_wizard_available is None:
        nav_wizard_available = has_own_ai_key(user)
    return {
        "nav_trips_count": nav_trips_count,
        "nav_in_progress_trip": in_progress,
        "nav_focus_trip": nav_focus_trip,
        "nav_focus_trips": active_trips,
        "nav_expenses_enabled": nav_expenses_enabled,
        "nav_wizard_available": nav_wizard_available,
    }
