import datetime
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_http_methods
from icalendar import Calendar
from icalendar import Event as ICalEvent

from trips.models import MainTransfer, Trip
from trips.utils import get_trip_for_owner_or_404


@require_http_methods(["GET", "POST"])
def calendar_feed_settings(request, trip_id):
    """Show the calendar feed URL and let the author rotate its token (owner only).

    Rotating assigns a fresh calendar_token, which invalidates the previous
    feed URL so a leaked or shared link can be revoked.
    """
    trip = get_trip_for_owner_or_404(trip_id, request.user)

    rotated = False
    if request.method == "POST":
        trip.calendar_token = uuid.uuid4()
        trip.save(update_fields=["calendar_token"])
        rotated = True
        messages.add_message(
            request,
            messages.SUCCESS,
            _("Calendar link reset. The previous URL no longer works."),
        )

    return TemplateResponse(
        request,
        "trips/calendar-feed-modal.html",
        {"trip": trip, "rotated": rotated},
    )


@login_not_required
def export_trip_ical(request, calendar_token):
    trip = get_object_or_404(Trip, calendar_token=calendar_token)

    cal = Calendar()
    cal.add("prodid", "-//Organize It//Webbo//IT")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", f"Trip: {trip.title}")

    # 1. Add Main Transfers
    for mt in trip.main_transfers.all():
        if mt.start_time and mt.end_time:
            if mt.direction == MainTransfer.Direction.ARRIVAL and trip.start_date:
                dt_start = datetime.datetime.combine(
                    trip.start_date, mt.start_time, tzinfo=None
                )
                dt_end = datetime.datetime.combine(
                    trip.start_date, mt.end_time, tzinfo=None
                )
                if dt_end < dt_start:
                    dt_end += datetime.timedelta(days=1)
            elif mt.direction == MainTransfer.Direction.DEPARTURE and trip.end_date:
                dt_start = datetime.datetime.combine(
                    trip.end_date, mt.start_time, tzinfo=None
                )
                dt_end = datetime.datetime.combine(
                    trip.end_date, mt.end_time, tzinfo=None
                )
                if dt_end < dt_start:
                    dt_end += datetime.timedelta(days=1)
            else:
                continue

            event = ICalEvent()
            event.add(
                "summary",
                f"{mt.get_type_display()}: {mt.origin_name} - {mt.destination_name}",
            )
            event.add("dtstart", dt_start)
            event.add("dtend", dt_end)
            event.add("location", f"{mt.origin_name} to {mt.destination_name}")
            if mt.notes:
                event.add("description", mt.notes)
            cal.add_component(event)

    days = list(trip.days.select_related("stay").prefetch_related("events"))

    # 2. Add Stays
    stays_dict = {}
    for day in days:
        if not day.stay:
            continue
        stay = day.stay
        if stay.id not in stays_dict:
            stays_dict[stay.id] = {"stay": stay, "days": []}
        stays_dict[stay.id]["days"].append(day.date)

    for stay_data in stays_dict.values():
        stay = stay_data["stay"]
        dates = sorted(stay_data["days"])
        start_date = dates[0]
        end_date = dates[-1] + datetime.timedelta(days=1)

        event = ICalEvent()
        event.add("summary", f"Soggiorno: {stay.name}")
        event.add("dtstart", start_date)
        event.add("dtend", end_date)
        if stay.address:
            event.add("location", stay.address)
        description_parts = []
        if stay.notes:
            description_parts.append(stay.notes)
        if stay.check_in:
            description_parts.append(f"Check-in: {stay.check_in.strftime('%H:%M')}")
        if stay.check_out:
            description_parts.append(f"Check-out: {stay.check_out.strftime('%H:%M')}")
        if stay.phone_number:
            description_parts.append(f"Phone: {stay.phone_number}")
        if stay.website:
            description_parts.append(f"Website: {stay.website}")

        if description_parts:
            event.add("description", "\n\n".join(description_parts))
        cal.add_component(event)

    # 3. Add Events
    for day in days:
        for ev in day.events.all():
            if ev.start_time:
                dt_start = datetime.datetime.combine(day.date, ev.start_time)
                if ev.estimated_duration:
                    dt_end = dt_start + ev.estimated_duration
                else:
                    dt_end = dt_start + datetime.timedelta(hours=1)

                event = ICalEvent()
                event.add("summary", ev.name)
                event.add("dtstart", dt_start)
                event.add("dtend", dt_end)
                if ev.address:
                    event.add("location", ev.address)

                description_parts = []
                if ev.notes:
                    description_parts.append(ev.notes)
                if ev.phone_number:
                    description_parts.append(f"Phone: {ev.phone_number}")
                if ev.website:
                    description_parts.append(f"Website: {ev.website}")
                if ev.opening_hours:
                    description_parts.append("Opening Hours:")
                    for idx, day_name in enumerate(
                        ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
                    ):
                        hours = ev.opening_hours.get(str(idx))
                        if hours:
                            description_parts.append(f"{day_name}: {hours}")

                if description_parts:
                    event.add("description", "\n\n".join(description_parts))
                cal.add_component(event)

    response = HttpResponse(cal.to_ical(), content_type="text/calendar")
    response["Content-Disposition"] = (
        f'attachment; filename="{trip.title}_calendar.ics"'
    )
    return response
