from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Q
from django.template.response import TemplateResponse

from trips.models import Day, Event, Stay, Trip

# Dropdown keeps the list light; the full results page can show more.
MAX_DROPDOWN_RESULTS = 5
MAX_PAGE_RESULTS = 50
MIN_QUERY_LENGTH = 2


@login_required
def global_search(request):
    """Search trips, events and stays by name across all the user's trips.

    The HTMX dropdown shows at most MAX_DROPDOWN_RESULTS per section and links
    to the full results page; a plain GET renders every match grouped by trip.
    """
    query = (request.GET.get("q") or "").strip()
    context = {"query": query}

    if len(query) >= MIN_QUERY_LENGTH:
        limit = MAX_DROPDOWN_RESULTS if request.htmx else MAX_PAGE_RESULTS
        accessible_trips = Trip.objects.filter(
            Q(author=request.user) | Q(collaborators=request.user),
            wizard_completed=True,
        ).distinct()

        trip_matches = list(
            accessible_trips.filter(
                Q(title__icontains=query) | Q(destination__icontains=query)
            ).order_by("title")[:limit]
        )
        event_matches = list(
            Event.objects.filter(trip__in=accessible_trips, name__icontains=query)
            .select_related("trip", "day")
            .order_by("name")[:limit]
        )
        stay_matches = list(
            Stay.objects.filter(days__trip__in=accessible_trips, name__icontains=query)
            .prefetch_related(
                Prefetch("days", queryset=Day.objects.select_related("trip"))
            )
            .distinct()
            .order_by("name")[:limit]
        )

        context.update(
            {
                "trip_matches": trip_matches,
                "event_matches": event_matches,
                "stay_matches": stay_matches,
                "has_results": bool(trip_matches or event_matches or stay_matches),
                # The full results page always shows the parent trip; the
                # dropdown does too when the user opted for details (full=1).
                "with_details": bool(request.GET.get("full")),
                "truncated": bool(
                    request.htmx
                    and (
                        len(trip_matches) == limit
                        or len(event_matches) == limit
                        or len(stay_matches) == limit
                    )
                ),
            }
        )

    return TemplateResponse(
        request,
        "trips/global-search-results.html"
        if request.htmx
        else "trips/global-search-page.html",
        context,
    )
