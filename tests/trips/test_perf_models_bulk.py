import json
from datetime import date, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from trips.expenses import ensure_expense_participants
from trips.models import TripCollaboration
from trips.utils.transport import get_airport_by_iata, get_station_by_id

pytestmark = pytest.mark.django_db


def test_reorder_events_uses_bulk_update(
    client, user_factory, trip_factory, event_factory
):
    user = user_factory()
    trip = trip_factory(author=user)
    day = trip.days.first()
    events = [
        event_factory(day=day, trip=trip, latitude=41.9, longitude=12.5, order=i)
        for i in range(4)
    ]
    client.force_login(user)

    reversed_pks = [e.pk for e in reversed(events)]
    with CaptureQueriesContext(connection) as ctx:
        res = client.post(
            reverse("trips:reorder-events", args=[day.pk]),
            data=json.dumps({"order": reversed_pks}),
            content_type="application/json",
        )
    assert res.status_code == 204
    event_updates = [
        q["sql"] for q in ctx if q["sql"].startswith('UPDATE "trips_event"')
    ]
    assert len(event_updates) == 1

    empty_res = client.post(
        reverse("trips:reorder-events", args=[day.pk]),
        data=json.dumps({"order": []}),
        content_type="application/json",
    )
    assert empty_res.status_code == 204


def test_stay_and_event_save_skip_select_when_coords_provided(
    user_factory, trip_factory, event_factory, stay_factory
):
    user = user_factory()
    trip = trip_factory(author=user)
    day = trip.days.first()
    stay = stay_factory(author=user, latitude=41.9, longitude=12.5)
    event = event_factory(day=day, trip=trip, latitude=41.9, longitude=12.5)

    stay.notes = "Updated"
    with CaptureQueriesContext(connection) as ctx_stay:
        stay.save(update_fields=["notes"])
    assert not any('FROM "trips_stay"' in q["sql"] for q in ctx_stay)

    event.order = 5
    with CaptureQueriesContext(connection) as ctx_event:
        event.save(update_fields=["order"])
    assert not any('FROM "trips_event"' in q["sql"] for q in ctx_event)


def test_day_save_update_fields_skips_destination_select(user_factory, trip_factory):
    user = user_factory()
    trip = trip_factory(author=user)
    day = trip.days.first()

    day.weather_data = {"temperature_max": 20}
    with CaptureQueriesContext(connection) as ctx:
        day.save(update_fields=["weather_data"])
    assert not any('FROM "trips_day"' in q["sql"] for q in ctx)


def test_new_user_profile_skips_trip_query(user_factory):
    with CaptureQueriesContext(connection) as ctx:
        user_factory()
    assert not any('FROM "trips_trip"' in q["sql"] for q in ctx)


def test_delete_stage_unpairs_events_in_single_update(
    client, user_factory, trip_factory, event_factory
):
    user = user_factory()
    start = date.today() + timedelta(days=10)
    trip = trip_factory(
        author=user, start_date=start, end_date=start + timedelta(days=3)
    )
    days = list(trip.days.order_by("number"))
    for d in days[:3]:
        d.destination = "CustomStage"
        d.save(update_fields=["destination"])
        event_factory(day=d, trip=trip, latitude=41.9, longitude=12.5)

    client.force_login(user)
    with CaptureQueriesContext(connection) as ctx:
        res = client.post(
            reverse("trips:delete-stage", args=[trip.pk]),
            data={"destination": "CustomStage"},
        )
    assert res.status_code in (200, 204)
    event_updates = [
        q["sql"] for q in ctx if q["sql"].startswith('UPDATE "trips_event"')
    ]
    assert len(event_updates) == 1


def test_ensure_expense_participants_batches_creates(user_factory, trip_factory):
    author = user_factory()
    trip = trip_factory(author=author, expenses_enabled=True)
    for _ in range(3):
        TripCollaboration.objects.create(
            trip=trip, user=user_factory(), added_by=author
        )

    with CaptureQueriesContext(connection) as ctx:
        ensure_expense_participants(trip)

    inserts = [
        q["sql"]
        for q in ctx
        if q["sql"].startswith('INSERT INTO "trips_expenseparticipant"')
    ]
    # 1 for author get_or_create + 1 bulk_create for all 3 collaborations
    assert len(inserts) <= 2


def test_transport_indexed_lookups():
    fco = get_airport_by_iata("fco")
    assert fco is not None and fco["iata_code"] == "FCO"
    assert get_airport_by_iata("ZZZZ") is None

    # Verify station lookup works (even for missing ID)
    assert get_station_by_id("nonexistent-id-999999") is None
