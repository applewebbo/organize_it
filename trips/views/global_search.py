from django.contrib.auth.decorators import login_required
from django.db.models import Max, Min, Prefetch, Q
from django.template.response import TemplateResponse
from django.utils.translation import gettext as _

from trips.models import Day, Event, Stay, Trip

MAX_RESULTS = 50
MIN_QUERY_LENGTH = 2

# Generic suggestions shown on the empty search page, mixed with destinations
# taken from the user's own trips so the examples feel personal.
GENERIC_EXAMPLES = [_("Hotels"), _("Museums"), _("Restaurants")]


def _search_examples(user):
    """Return a short list of example queries: user destinations + generics."""
    destinations = (
        Trip.objects.filter(
            Q(author=user) | Q(collaborators=user), wizard_completed=True
        )
        .exclude(destination="")
        .values_list("destination", flat=True)
        .distinct()
        .order_by("?")[:3]
    )
    return [*destinations, *GENERIC_EXAMPLES]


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
        "with_details": True,
        "examples": _search_examples(request.user),
    }

    if len(query) >= MIN_QUERY_LENGTH:
        accessible_trips = Trip.objects.filter(
            Q(author=request.user) | Q(collaborators=request.user),
            wizard_completed=True,
        ).distinct()

        context.update(
            {
                "trip_matches": list(
                    accessible_trips.filter(
                        Q(title__icontains=query) | Q(destination__icontains=query)
                    ).order_by("title")[:MAX_RESULTS]
                ),
                "event_matches": list(
                    Event.objects.filter(
                        trip__in=accessible_trips, name__icontains=query
                    )
                    .select_related("trip", "day")
                    .order_by("name")[:MAX_RESULTS]
                ),
                "stay_matches": list(
                    Stay.objects.filter(
                        days__trip__in=accessible_trips, name__icontains=query
                    )
                    .annotate(
                        first_day_date=Min("days__date"),
                        last_day_date=Max("days__date"),
                    )
                    .prefetch_related(
                        Prefetch("days", queryset=Day.objects.select_related("trip"))
                    )
                    .distinct()
                    .order_by("name")[:MAX_RESULTS]
                ),
            }
        )
        context["has_results"] = bool(
            context["trip_matches"]
            or context["event_matches"]
            or context["stay_matches"]
        )

    return TemplateResponse(request, "trips/global-search-page.html", context)
