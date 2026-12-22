from django.contrib.auth.decorators import login_required
from django.db.models import Max, Min, Prefetch, Q
from django.template.response import TemplateResponse

from trips.models import Day, Event, Stay, Trip

MAX_RESULTS = 50
MIN_QUERY_LENGTH = 2


@login_required
def global_search(request):
    """Search trips, events and stays by name across all the user's trips.

    Full results page: every match is grouped by section with the parent trip
    details; events and stays open the shared detail modal, only trips link
    directly.
    """
    query = (request.GET.get("q") or "").strip()
    context = {
        "query": query,
        "min_query_length": MIN_QUERY_LENGTH,
        "query_too_short": bool(query) and len(query) < MIN_QUERY_LENGTH,
    }

    if len(query) >= MIN_QUERY_LENGTH:
        accessible_trips = Trip.objects.filter(
            Q(author=request.user) | Q(collaborators=request.user),
            wizard_completed=True,
        ).distinct()

        event_matches = list(
            Event.objects.filter(trip__in=accessible_trips, name__icontains=query)
            .select_related("trip", "day", "experience", "meal")
            .order_by("name")[:MAX_RESULTS]
        )
        trip_matches = list(
            accessible_trips.filter(
                Q(title__icontains=query) | Q(destination__icontains=query)
            ).order_by("title")[:MAX_RESULTS]
        )
        stay_matches = list(
            Stay.objects.filter(days__trip__in=accessible_trips, name__icontains=query)
            .annotate(
                first_day_date=Min("days__date"),
                last_day_date=Max("days__date"),
            )
            .prefetch_related(
                Prefetch("days", queryset=Day.objects.select_related("trip"))
            )
            .distinct()
            .order_by("name")[:MAX_RESULTS]
        )
        experiences_count = sum(1 for e in event_matches if e.category != 3)
        meals_count = sum(1 for e in event_matches if e.category == 3)
        context.update(
            {
                "trip_matches": trip_matches,
                "event_matches": event_matches,
                "stay_matches": stay_matches,
                "experiences_count": experiences_count,
                "meals_count": meals_count,
                "total_matches_count": len(trip_matches)
                + len(event_matches)
                + len(stay_matches),
            }
        )
        context["has_results"] = bool(
            context["trip_matches"]
            or context["event_matches"]
            or context["stay_matches"]
        )

    return TemplateResponse(
        request,
        "trips/global-search-results.html"
        if request.htmx
        else "trips/global-search-page.html",
        context,
    )
