import logging
from datetime import date
from decimal import Decimal
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.core.cache import cache
from django.db.models import (
    Count,
    DecimalField,
    IntegerField,
    Max,
    Min,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.utils.translation import override as translation_override
from django.views.decorators.http import require_http_methods
from django_q.tasks import async_task
from weasyprint import HTML

from accounts.models import Profile, get_profile
from suggestions.services import has_own_ai_key, should_show_shared_key_notice
from trips.forms import TripForm
from trips.models import (
    Day,
    Event,
    Expense,
    MainTransfer,
    ShareLink,
    Stay,
    Trip,
    TripCollaboration,
)
from trips.utils import (
    geocode_trip_destination,
    get_flight_origin_icao,
    get_trip_for_editor_or_404,
    get_trip_for_owner_or_404,
    get_trip_stages,
    get_trips,
    group_days_by_destination,
    group_unpaired_events_by_stage,
    process_trip_image,
    search_unsplash_photos,
    search_wikimedia_photos,
)

logger = logging.getLogger(__name__)


def _schedule_cover_photo_download(trip, photo_id, photo_source):
    """Re-fetch the selected cover photo's metadata and schedule its download.

    The selected photo is only an id from the earlier search response, so it
    needs to be re-fetched from its source (Unsplash or Wikimedia Commons)
    before handing it to the background download task.
    """
    task_name = (
        "trips.tasks.download_trip_wikimedia_photo"
        if photo_source == "wikimedia"
        else "trips.tasks.download_trip_unsplash_photo"
    )
    photo_data = cache.get(f"cover_photo_{photo_id}")
    if not photo_data:
        photos = (
            search_wikimedia_photos(trip.destination, per_page=10)
            if photo_source == "wikimedia"
            else search_unsplash_photos(trip.destination, per_page=10)
        )
        if photos:
            photo_data = next((p for p in photos if p["id"] == photo_id), None)

    if photo_data:
        async_task(task_name, trip.pk, photo_data)


def _build_home_showcase_context(context: dict) -> dict:
    """Populate lightweight Showcase summary metrics for the authenticated home."""
    featured_trip = context.get("fav_trip") or context.get("latest_trip")
    other_trips = context.get("other_trips")
    wizard_draft = context.get("wizard_draft")
    upcoming_limit = 3 if wizard_draft else 4
    upcoming_trips = (
        list(other_trips[:upcoming_limit]) if other_trips is not None else []
    )

    if not featured_trip:
        return {
            "featured_trip": None,
            "experiences_count": 0,
            "meals_count": 0,
            "unpaired_count": 0,
            "stays_count": 0,
            "stays_names": [],
            "checklist_done": 0,
            "checklist_total": 0,
            "expenses_total": Decimal("0"),
            "in_progress_day": None,
            "in_progress_first_event": None,
            "featured_weather_day": None,
            "upcoming_trips": upcoming_trips,
        }

    event_stats = featured_trip.all_events.aggregate(
        experiences_count=Count("id", filter=Q(category=2)),
        meals_count=Count("id", filter=Q(category=3)),
        unpaired_count=Count("id", filter=Q(day__isnull=True)),
    )
    checklist_stats = featured_trip.checklist_items.aggregate(
        checklist_total=Count("id"),
        checklist_done=Count("id", filter=Q(completed=True)),
    )
    expenses_total = featured_trip.expenses.aggregate(total=Sum("amount"))[
        "total"
    ] or Decimal("0")

    stays_qs = context.get("stays")
    stays_list = list(stays_qs) if stays_qs is not None else []
    stays_names = [stay.name for stay in stays_list[:2]]

    featured_days = list(featured_trip.days.all())
    in_progress_day = None
    in_progress_first_event = None
    if featured_days:
        if featured_trip.status == Trip.Status.IN_PROGRESS:
            today = date.today()
            in_progress_day = next(
                (d for d in featured_days if d.date == today), featured_days[0]
            )
        elif featured_trip.status in (
            Trip.Status.NOT_STARTED,
            Trip.Status.IMPENDING,
        ):
            in_progress_day = featured_days[0]
        if in_progress_day is not None:
            day_events = list(in_progress_day.events.all())
            in_progress_first_event = day_events[0] if day_events else None

    featured_weather_day = in_progress_day or (
        featured_days[0] if featured_days else None
    )

    return {
        "featured_trip": featured_trip,
        "experiences_count": event_stats["experiences_count"],
        "meals_count": event_stats["meals_count"],
        "unpaired_count": event_stats["unpaired_count"],
        "stays_count": len(stays_list),
        "stays_names": stays_names,
        "checklist_done": checklist_stats["checklist_done"],
        "checklist_total": checklist_stats["checklist_total"],
        "expenses_total": expenses_total,
        "in_progress_day": in_progress_day,
        "in_progress_first_event": in_progress_first_event,
        "featured_weather_day": featured_weather_day,
        "upcoming_trips": upcoming_trips,
    }


@login_not_required
def home(request):
    """Home page"""
    context = {}
    if request.user.is_authenticated:
        try:
            context = get_trips(request.user)
            context.update(_build_home_showcase_context(context))
            context["show_guide"] = request.session.get("show_guide", False)
            wizard_available = has_own_ai_key(request.user)
            request._wizard_available = wizard_available
            context["wizard_available"] = wizard_available
        except Profile.DoesNotExist:
            pass
    return TemplateResponse(request, "trips/index.html", context)


def toggle_guide(request):
    """Toggle the visibility of the quick guide in home page"""
    if request.method == "POST":
        current_state = request.session.get("show_guide", False)
        request.session["show_guide"] = not current_state
    return HttpResponse(status=204)


def _annotate_trip_list_qs(qs):
    """Annotate Trip queryset with summary counts, arrival transfer, and expenses."""
    days_subq = (
        Day.objects.filter(trip=OuterRef("pk"))
        .values("trip")
        .annotate(c=Count("id"))
        .values("c")
    )
    events_subq = (
        Event.objects.filter(trip=OuterRef("pk"))
        .values("trip")
        .annotate(c=Count("id"))
        .values("c")
    )
    experiences_subq = (
        Event.objects.filter(trip=OuterRef("pk"), category=Event.Category.EXPERIENCE)
        .values("trip")
        .annotate(c=Count("id"))
        .values("c")
    )
    meals_subq = (
        Event.objects.filter(trip=OuterRef("pk"), category=Event.Category.MEAL)
        .values("trip")
        .annotate(c=Count("id"))
        .values("c")
    )
    stays_subq = (
        Day.objects.filter(trip=OuterRef("pk"), stay__isnull=False)
        .values("trip")
        .annotate(c=Count("stay", distinct=True))
        .values("c")
    )
    transfer_subq = MainTransfer.objects.filter(
        trip=OuterRef("pk"),
        direction=MainTransfer.Direction.ARRIVAL,
    ).values("type")[:1]
    expenses_subq = (
        Expense.objects.filter(trip=OuterRef("pk"))
        .values("trip")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    collabs_subq = (
        TripCollaboration.objects.filter(trip=OuterRef("pk"))
        .values("trip")
        .annotate(c=Count("id"))
        .values("c")
    )
    return qs.annotate(
        days_count=Coalesce(Subquery(days_subq, output_field=IntegerField()), 0),
        events_count=Coalesce(Subquery(events_subq, output_field=IntegerField()), 0),
        experiences_count=Coalesce(
            Subquery(experiences_subq, output_field=IntegerField()), 0
        ),
        meals_count=Coalesce(Subquery(meals_subq, output_field=IntegerField()), 0),
        distinct_stays_count=Coalesce(
            Subquery(stays_subq, output_field=IntegerField()), 0
        ),
        arrival_transfer_type=Subquery(transfer_subq),
        expenses_total=Coalesce(
            Subquery(expenses_subq, output_field=DecimalField()),
            Value(Decimal("0")),
        ),
        collaborators_count=Coalesce(
            Subquery(collabs_subq, output_field=IntegerField()), 0
        ),
    )


def trip_list(request):
    """List of all trips with HTMX filtering and inline sorting."""
    if request.htmx:
        template = "trips/trip-list.html#trip-list"
    else:
        template = "trips/trip-list.html"

    trip_filter = request.GET.get("filter", "all")
    if trip_filter not in {"all", "active", "shared", "draft", "archived"}:
        trip_filter = "all"

    sort = request.GET.get("sort", "date_desc")
    sort_map = {
        "date_desc": "-start_date",
        "date_asc": "start_date",
        "name_asc": "title",
        "name_desc": "-title",
    }
    if sort not in sort_map:
        sort = "date_desc"
    order_by = sort_map[sort]

    active_trips = _annotate_trip_list_qs(
        Trip.objects.filter(author=request.user, wizard_completed=True)
        .exclude(status=5)
        .prefetch_related("days")
    ).order_by(order_by)
    archived_trips = _annotate_trip_list_qs(
        Trip.objects.filter(
            author=request.user, status=5, wizard_completed=True
        ).prefetch_related("days")
    ).order_by(order_by)
    shared_trips = _annotate_trip_list_qs(
        Trip.objects.filter(collaborators=request.user, wizard_completed=True)
        .exclude(status=5)
        .select_related("author__profile")
        .prefetch_related("days")
    ).order_by(order_by)

    draft_list = list(
        Trip.objects.filter(author=request.user, wizard_completed=False).order_by(
            "-wizard_started_at"
        )
    )
    wizard_draft = draft_list[0] if draft_list else None

    active_list = list(active_trips)
    archived_list = list(archived_trips)
    shared_list = list(shared_trips)

    active_count = len(active_list)
    shared_count = len(shared_list)
    draft_count = len(draft_list)
    archived_count = len(archived_list)
    all_count = active_count + shared_count + draft_count + archived_count

    transfer_labels = dict(MainTransfer.Type.choices)

    def _make_trip_row(trip, *, is_shared=False):
        return {
            "kind": "trip",
            "trip": trip,
            "is_shared": is_shared,
            "arrival_transfer_label": transfer_labels.get(
                trip.arrival_transfer_type, ""
            ),
        }

    top_active_trips = active_list[:3] if trip_filter in {"all", "active"} else []

    if trip_filter == "active":
        table_rows = [_make_trip_row(t) for t in active_list[3:]]
    elif trip_filter == "shared":
        table_rows = [_make_trip_row(t, is_shared=True) for t in shared_list]
    elif trip_filter == "draft":
        table_rows = [{"kind": "draft", "trip": d} for d in draft_list]
    elif trip_filter == "archived":
        table_rows = [_make_trip_row(t) for t in archived_list]
    else:
        table_rows = (
            [{"kind": "draft", "trip": d} for d in draft_list]
            + [_make_trip_row(t) for t in active_list[3:]]
            + [_make_trip_row(t, is_shared=True) for t in shared_list]
            + [_make_trip_row(t) for t in archived_list]
        )

    wizard_available = has_own_ai_key(request.user)
    request._wizard_available = wizard_available
    context = {
        "active_trips": active_trips,
        "archived_trips": archived_trips,
        "shared_trips": shared_trips,
        "wizard_draft": wizard_draft,
        "wizard_available": wizard_available,
        "trip_filter": trip_filter,
        "sort": sort,
        "all_count": all_count,
        "active_count": active_count,
        "shared_count": shared_count,
        "draft_count": draft_count,
        "archived_count": archived_count,
        "top_active_trips": top_active_trips,
        "table_rows": table_rows,
    }
    return TemplateResponse(request, template, context)


def trip_detail(request, pk):
    """
    Detail Page for the selected trip.
    Uses window functions to efficiently detect event overlaps within each day.
    """

    qs = Trip.objects.prefetch_related(
        Prefetch(
            "days__events",
            queryset=Event.objects.select_related("experience", "meal").order_by(
                "order", "pk"
            ),
        ),
        Prefetch(
            "days__stay",
            queryset=Stay.objects.select_related("author"),
        ),
        "days__plan_stops",
        Prefetch(
            "collaborations",
            queryset=TripCollaboration.objects.select_related("user__profile"),
        ),
        "links",
    ).select_related("author__profile")

    trip = get_object_or_404(
        qs.filter(Q(author=request.user) | Q(collaborators=request.user)).distinct(),
        pk=pk,
    )
    unpaired_events = list(trip.all_events.filter(day__isnull=True))
    stages = get_trip_stages(trip)
    grouped_unpaired_events = group_unpaired_events_by_stage(stages, unpaired_events)

    # Get unique stays ordered by first day date
    stays = (
        Stay.objects.filter(days__trip=trip)
        .annotate(first_day_date=Min("days__date"), last_day_date=Max("days__date"))
        .distinct()
        .order_by("first_day_date")
    )

    # Get main transfers in a single query, joining the connection destination
    transfers = list(
        MainTransfer.objects.filter(trip=trip).select_related(
            "connection__event", "connection__stay"
        )
    )
    arrival_transfer = next(
        (t for t in transfers if t.direction == MainTransfer.Direction.ARRIVAL), None
    )
    departure_transfer = next(
        (t for t in transfers if t.direction == MainTransfer.Direction.DEPARTURE), None
    )

    # Check user preference for default view
    profile = get_profile(request.user)
    show_map = profile.default_map_view == "map"

    # Day is ordered by "number" by default, so reuse the prefetched days
    days = list(trip.days.all())
    day_groups = group_days_by_destination(days)
    experiences_count = sum(
        1
        for d in days
        for e in d.events.all()
        if e.category == Event.Category.EXPERIENCE
    )
    meals_count = sum(
        1 for d in days for e in d.events.all() if e.category == Event.Category.MEAL
    )
    links = list(trip.links.all())

    first_day = days[0] if days else None
    last_day = days[-1] if days else None

    context = {
        "trip": trip,
        "stays": stays,
        "unpaired_events": unpaired_events,
        "grouped_unpaired_events": grouped_unpaired_events,
        "has_custom_stages": any(not s["is_main"] for s in stages),
        "experiences_count": experiences_count,
        "meals_count": meals_count,
        "links": links,
        "arrival_transfer": arrival_transfer,
        "departure_transfer": departure_transfer,
        "both_transfers_exist": arrival_transfer is not None
        and departure_transfer is not None,
        "show_map": show_map,
        "today": date.today(),
        "arrival_origin_icao": get_flight_origin_icao(arrival_transfer),
        "departure_origin_icao": get_flight_origin_icao(departure_transfer),
        "day_groups": day_groups,
        "show_transfer_info": profile.show_transfer_info,
        "show_weather": profile.show_weather,
        "ai_suggestions_enabled": profile.ai_suggestions_enabled,
        "show_shared_key_notice": should_show_shared_key_notice(request.user, trip),
        "from_home_duration": first_day.transfer_duration_from_prev
        if first_day and not arrival_transfer
        else None,
        "from_home_distance": first_day.transfer_distance_from_prev
        if first_day and not arrival_transfer
        else None,
        "from_home_destination": (first_day.destination or trip.destination)
        if first_day and not arrival_transfer
        else None,
        "to_home_duration": last_day.transfer_to_home_duration
        if last_day and not departure_transfer
        else None,
        "to_home_distance": last_day.transfer_to_home_distance
        if last_day and not departure_transfer
        else None,
        "to_home_destination": (last_day.destination or trip.destination)
        if last_day and not departure_transfer
        else None,
    }
    if request.htmx:
        if request.htmx.target == "unpaired-events-card":
            template = "trips/trip-detail.html#unpaired"
        else:
            template = "trips/trip-detail.html#days"
    else:
        template = "trips/trip-detail.html"
    return TemplateResponse(request, template, context)


def trip_create(request):
    if request.method == "POST":
        form = TripForm(request.POST, request.FILES)
        if form.is_valid():
            trip = form.save(commit=False)
            trip.author = request.user

            # Process uploaded image if present (synchronous, takes priority)
            if request.FILES.get("image"):  # pragma: no cover
                processed_image = process_trip_image(request.FILES["image"])
                if processed_image:
                    trip.image = processed_image
                    trip.image_metadata = {"source": "upload"}

            # Schedule photo download in background (only when no direct upload)
            selected_photo_id = form.cleaned_data.get("selected_photo_id")
            selected_photo_source = (
                form.cleaned_data.get("selected_photo_source") or "unsplash"
            )
            if selected_photo_id and not request.FILES.get("image"):
                trip.image = None
                trip.image_metadata = {
                    "source": selected_photo_source,
                    "pending": True,
                }

            trip.save()

            if selected_photo_id and not request.FILES.get("image"):
                _schedule_cover_photo_download(
                    trip, selected_photo_id, selected_photo_source
                )
            dest_lat = form.cleaned_data.get("destination_latitude")
            dest_lon = form.cleaned_data.get("destination_longitude")
            if dest_lat is not None and dest_lon is not None:
                Day.objects.filter(trip=trip).filter(
                    Q(destination="") | Q(destination=trip.destination)
                ).update(destination_latitude=dest_lat, destination_longitude=dest_lon)
            else:
                geocode_trip_destination(trip)
            messages.add_message(
                request,
                messages.SUCCESS,
                _("<strong>%(title)s</strong> added successfully")
                % {"title": trip.title},
            )
            if request.GET.get("next") == "list":
                return HttpResponse(
                    status=204, headers={"HX-Redirect": reverse("trips:trip-list")}
                )
            return HttpResponse(status=204, headers={"HX-Trigger": "tripSaved"})
        context = {"form": form}
        return TemplateResponse(request, "trips/trip-create.html", context)

    form = TripForm()
    context = {"form": form}
    return TemplateResponse(request, "trips/trip-create.html", context)


@require_http_methods(["DELETE"])
def trip_delete(request, pk):
    trip = get_trip_for_owner_or_404(pk, request.user)
    trip.delete()
    messages.add_message(
        request,
        messages.ERROR,
        _("<strong>%(title)s</strong> deleted successfully") % {"title": trip.title},
    )
    return HttpResponse(
        status=204,
        headers={"HX-Trigger": "tripSaved"},
    )


def trip_update(request, pk):
    trip = get_trip_for_editor_or_404(pk, request.user)
    if request.method == "POST":
        form = TripForm(request.POST, request.FILES, instance=trip)
        if form.is_valid():
            trip = form.save(commit=False)

            # Process uploaded image if present (synchronous, takes priority)
            if request.FILES.get("image"):  # pragma: no cover
                processed_image = process_trip_image(request.FILES["image"])
                if processed_image:
                    trip.image = processed_image
                    trip.image_metadata = {"source": "upload"}

            # Schedule photo download in background (only when no direct upload)
            selected_photo_id = form.cleaned_data.get("selected_photo_id")
            selected_photo_source = (
                form.cleaned_data.get("selected_photo_source") or "unsplash"
            )
            if selected_photo_id and not request.FILES.get("image"):
                trip.image = None
                trip.image_metadata = {
                    "source": selected_photo_source,
                    "pending": True,
                }

            trip.save()

            if selected_photo_id and not request.FILES.get("image"):
                _schedule_cover_photo_download(
                    trip, selected_photo_id, selected_photo_source
                )
            dest_lat = form.cleaned_data.get("destination_latitude")
            dest_lon = form.cleaned_data.get("destination_longitude")
            if dest_lat is not None and dest_lon is not None:
                Day.objects.filter(trip=trip).filter(
                    Q(destination="") | Q(destination=trip.destination)
                ).update(destination_latitude=dest_lat, destination_longitude=dest_lon)
            else:
                geocode_trip_destination(trip)
            messages.add_message(
                request,
                messages.SUCCESS,
                _("<strong>%(title)s</strong> updated successfully")
                % {"title": trip.title},
            )
            return HttpResponse(status=204, headers={"HX-Refresh": "true"})
        context = {"form": form, "is_update": True}
        return TemplateResponse(request, "trips/trip-create.html", context)

    form = TripForm(instance=trip)
    context = {"form": form, "is_update": True}
    return TemplateResponse(request, "trips/trip-create.html", context)


def trip_archive(request, pk):
    trip = get_trip_for_owner_or_404(pk, request.user)
    trip.status = 5
    trip.save()

    # Reset fav_trip if this trip was the favourite
    profile = get_profile(request.user)
    if profile.fav_trip == trip:
        profile.fav_trip = None
        profile.save()

    messages.add_message(
        request,
        messages.SUCCESS,
        _("<strong>%(title)s</strong> archived successfully") % {"title": trip.title},
    )
    return HttpResponse(
        status=204,
        headers={"HX-Trigger": "tripSaved"},
    )


def trip_unarchive(request, pk):
    trip = get_trip_for_owner_or_404(pk, request.user)
    trip.status = Trip.Status.NOT_STARTED
    trip.save()
    messages.add_message(
        request,
        messages.SUCCESS,
        _("<strong>%(title)s</strong> unarchived successfully") % {"title": trip.title},
    )
    return HttpResponse(
        status=204,
        headers={"HX-Trigger": "tripSaved", "HX-Refresh": "true"},
    )


def validate_dates(request):
    """
    Validate the start and end dates of a trip.
    If the start date is after the end date or before today, return an HTML snippet with an error message.
    """
    start_date = request.POST.get("start_date")
    end_date = request.POST.get("end_date")
    errors = []

    # Parse dates if present
    try:
        if start_date:
            start_date_obj = date.fromisoformat(start_date)
        else:
            start_date_obj = None
        if end_date:
            end_date_obj = date.fromisoformat(end_date)
        else:
            end_date_obj = None
    except ValueError:
        # If parsing fails, skip further checks
        return HttpResponse("")

    # Check if start_date is before today
    trip_id = request.GET.get("trip_id")
    if not trip_id and start_date_obj and start_date_obj < date.today():
        errors.append(_("Start date must be after today."))

    # Check if start_date is after end_date
    if start_date_obj and end_date_obj and start_date_obj > end_date_obj:
        errors.append(_("Start date cannot be after end date."))

    if errors:
        html = "".join(
            [
                format_html(
                    """
                <div class="alert alert-error alert-soft flex items-center gap-2 mt-2" x-data>
                    <svg class="w-5 h-5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
                            d="M12 8v4m0 4h.01M21 12A9 9 0 1 1 3 12a9 9 0 0 1 18 0Z" />
                    </svg>
                    <span>{}</span>
                </div>
                """,
                    error,
                )
                for error in errors
            ]
        )
        return HttpResponse(html)
    return HttpResponse("")


def search_trip_images(request):
    """HTMX endpoint for searching cover images using destination.

    Always queries both Unsplash and Wikimedia Commons (fallback source with
    much broader coverage for lesser-known destinations) and shows them as
    two separate, source-labeled rows. A source that returns no results is
    simply omitted rather than shown as an empty row.
    """
    if request.method == "POST":
        query = request.POST.get("destination", "").strip()
        trip_id = request.POST.get("trip_id")

        if not query:
            return TemplateResponse(
                request,
                "trips/includes/image-search-results.html",
                {"error": _("Please enter a destination first")},
            )

        unsplash_photos = search_unsplash_photos(query, per_page=5) or []
        wikimedia_photos = search_wikimedia_photos(query, per_page=5) or []

        if not unsplash_photos and not wikimedia_photos:
            return TemplateResponse(
                request,
                "trips/includes/image-search-results.html",
                {"error": _("No images found for '{query}'").format(query=query)},
            )

        for photo in unsplash_photos + wikimedia_photos:
            cache.set(f"cover_photo_{photo['id']}", photo, 3600)

        return TemplateResponse(
            request,
            "trips/includes/image-search-results.html",
            {
                "unsplash_photos": unsplash_photos,
                "wikimedia_photos": wikimedia_photos,
                "trip_id": trip_id,
                "query": query,
            },
        )

    return HttpResponse(status=405)


@require_http_methods(["GET"])
def trip_image_status(request, pk):
    """HTMX polling endpoint: returns spinner fragment while Unsplash task is pending, image when ready."""
    from trips.utils import accessible_trips_qs

    trip = get_object_or_404(accessible_trips_qs(request.user), pk=pk)
    return TemplateResponse(
        request,
        "trips/includes/trip-image-status-fragment.html",
        {"trip": trip},
    )


@login_not_required
def shared_trip_detail(request, token):
    """Public read-only view for a shared trip. No login required."""
    link = get_object_or_404(ShareLink.objects.select_related("trip"), id=token)

    if not link.is_valid:
        if link.expires_at:
            return TemplateResponse(request, "trips/link-expired.html", status=410)
        return TemplateResponse(request, "trips/link-revoked.html", status=410)

    days = link.trip.days.prefetch_related(
        Prefetch(
            "events",
            queryset=Event.objects.all().order_by("order", "pk"),
        ),
        Prefetch(
            "stay",
            queryset=Stay.objects.select_related("author"),
        ),
    ).order_by("date")

    context = {
        "trip": link.trip,
        "days": days,
        "is_shared_view": True,
        "permission_level": link.permission_level,
    }
    return TemplateResponse(request, "trips/shared-trip-detail.html", context)


def build_pdf_export_context(trip):
    """Build the template context for the trip PDF export."""
    days = list(
        trip.days.prefetch_related(
            Prefetch("events", queryset=Event.objects.order_by("order", "pk")),
            "stay",
        )
        .select_related("trip")
        .order_by("number")
    )
    seen_stays: set[int] = set()
    events_count = 0
    for day in days:
        if day.stay_id and day.stay_id not in seen_stays:
            day.show_stay = True
            seen_stays.add(day.stay_id)
        else:
            day.show_stay = False
        events_count += len(day.events.all())

    arrival_transfer = MainTransfer.objects.filter(
        trip=trip, direction=MainTransfer.Direction.ARRIVAL
    ).first()
    departure_transfer = MainTransfer.objects.filter(
        trip=trip, direction=MainTransfer.Direction.DEPARTURE
    ).first()
    main_transfers = [mt for mt in (arrival_transfer, departure_transfer) if mt]
    links = list(trip.links.all())

    summary = {
        "days": len(days),
        "events": events_count,
        "stays": len(seen_stays),
        "links": len(links),
    }

    trip_image_url = None
    if trip.image:
        try:
            trip_image_url = f"file://{trip.image.path}"
        except NotImplementedError, ValueError:
            trip_image_url = trip.image.url

    return {
        "trip": trip,
        "trip_image_url": trip_image_url,
        "days": days,
        "arrival_transfer": arrival_transfer,
        "departure_transfer": departure_transfer,
        "main_transfers": main_transfers,
        "links": links,
        "summary": summary,
    }


def export_trip_pdf(request, pk):
    """Export a trip itinerary as a PDF file."""
    trip = get_object_or_404(
        Trip.objects.filter(
            Q(author=request.user) | Q(collaborators=request.user)
        ).distinct(),
        pk=pk,
    )

    context = build_pdf_export_context(trip)
    language = get_profile(request.user).language or "en"
    with translation_override(language):
        html_string = render_to_string("trips/trip-pdf.html", context, request=request)
    pdf_file = BytesIO()
    HTML(string=html_string, base_url=request.build_absolute_uri("/")).write_pdf(
        pdf_file
    )
    pdf_file.seek(0)

    filename = f"trip-{trip.pk}-itinerary.pdf"
    response = HttpResponse(pdf_file, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
