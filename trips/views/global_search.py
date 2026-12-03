from django.contrib.auth.decorators import login_required
from django.db.models import Max, Min, Prefetch, Q
from django.template.response import TemplateResponse

from trips.models import Day, Event, Stay, Trip

# The HTMX dropdown keeps the list light; the full results page can show more.
MAX_DROPDOWN_RESULTS = 5
MAX_PAGE_RESULTS = 50
MIN_QUERY_LENGTH = 2


@login_required
def global_search(request):
    """Search trips, events and stays by name across all the user's trips.

    The HTMX dropdown shows at most MAX_DROPDOWN_RESULTS per section and links
    to the full results page; a plain GET — or a live search on that page
    (``full=1``) — renders every match with the parent trip details.
    """
    query = (request.GET.get("q") or "").strip()
    full = bool(request.GET.get("full"))
    # Dropdown mode: live search in the sidebar / mobile bar.
    dropdown = bool(request.htmx) and not full
    context = {"query": query, "with_details": not dropdown}

    if len(query) >= MIN_QUERY_LENGTH:
        limit = MAX_DROPDOWN_RESULTS if dropdown else MAX_PAGE_RESULTS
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
            .annotate(first_day_date=Min("days__date"), last_day_date=Max("days__date"))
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
                "truncated": dropdown
                and (
                    len(trip_matches) == limit
                    or len(event_matches) == limit
                    or len(stay_matches) == limit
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
