from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Q
from django.template.response import TemplateResponse

from trips.models import Day, Event, Stay, Trip

# Cap on total results so the dropdown stays light on trips with many matches.
MAX_RESULTS = 20
MIN_QUERY_LENGTH = 2


@login_required
def global_search(request):
    """Search trips, events and stays by name across all the user's trips.

    Results are grouped by trip and rendered as an HTMX partial; a plain GET
    renders the same content as a full page so the URL is shareable.
    """
    query = (request.GET.get("q") or "").strip()
    context = {"query": query}

    if len(query) >= MIN_QUERY_LENGTH:
        accessible_trips = Trip.objects.filter(
            Q(author=request.user) | Q(collaborators=request.user),
            wizard_completed=True,
        ).distinct()

        trip_matches = list(
            accessible_trips.filter(
                Q(title__icontains=query) | Q(destination__icontains=query)
            ).order_by("title")[:MAX_RESULTS]
        )
        event_matches = list(
            Event.objects.filter(trip__in=accessible_trips, name__icontains=query)
            .select_related("trip", "day")
            .order_by("name")[:MAX_RESULTS]
        )
        stay_matches = list(
            Stay.objects.filter(days__trip__in=accessible_trips, name__icontains=query)
            .prefetch_related(
                Prefetch("days", queryset=Day.objects.select_related("trip"))
            )
            .distinct()
            .order_by("name")[:MAX_RESULTS]
        )

        context.update(
            {
                "trip_matches": trip_matches,
                "event_matches": event_matches,
                "stay_matches": stay_matches,
                "has_results": bool(trip_matches or event_matches or stay_matches),
            }
        )

    return TemplateResponse(
        request,
        "trips/global-search-results.html"
        if request.htmx
        else "trips/global-search-page.html",
        context,
    )
