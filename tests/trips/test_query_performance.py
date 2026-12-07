from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from trips.expenses import build_expense_summary, ensure_expense_participants
from trips.models import (
    Event,
    Expense,
    ExpenseParticipant,
    ExpenseShare,
    MainTransfer,
    TripCollaboration,
)

pytestmark = pytest.mark.django_db


def _create_populated_trip(
    user_factory,
    trip_factory,
    event_factory,
    stay_factory,
    *,
    num_days,
    num_events,
    num_collaborators,
):
    author = user_factory()
    author.profile.ai_suggestions_enabled = True
    author.profile.save()

    start = date.today() + timedelta(days=30)
    trip = trip_factory(
        author=author,
        start_date=start,
        end_date=start + timedelta(days=num_days - 1),
        wizard_completed=True,
    )
    days = list(trip.days.order_by("number"))
    stay = stay_factory(author=author, latitude=41.9, longitude=12.5)
    for d in days:
        d.stay = stay
        d.save(update_fields=["stay"])

    for i in range(num_events):
        day = days[i % len(days)]
        event_factory(
            day=day,
            trip=trip,
            latitude=41.9 + i * 0.001,
            longitude=12.5 + i * 0.001,
            order=i,
        )

    for _ in range(num_collaborators):
        collab_user = user_factory()
        TripCollaboration.objects.create(trip=trip, user=collab_user, added_by=author)

    MainTransfer.objects.create(
        trip=trip,
        direction=MainTransfer.Direction.ARRIVAL,
        type=MainTransfer.Type.PLANE,
    )
    return author, trip


def test_trip_detail_constant_queries(
    client, user_factory, trip_factory, event_factory, stay_factory
):
    author_small, trip_small = _create_populated_trip(
        user_factory,
        trip_factory,
        event_factory,
        stay_factory,
        num_days=2,
        num_events=1,
        num_collaborators=0,
    )
    client.force_login(author_small)
    with CaptureQueriesContext(connection) as ctx_small:
        res_small = client.get(reverse("trips:trip-detail", args=[trip_small.pk]))
    assert res_small.status_code == 200

    author_large, trip_large = _create_populated_trip(
        user_factory,
        trip_factory,
        event_factory,
        stay_factory,
        num_days=5,
        num_events=8,
        num_collaborators=3,
    )
    client.force_login(author_large)
    with CaptureQueriesContext(connection) as ctx_large:
        res_large = client.get(reverse("trips:trip-detail", args=[trip_large.pk]))
    assert res_large.status_code == 200

    assert len(ctx_large) == len(ctx_small)


def test_home_constant_queries(
    client, user_factory, trip_factory, event_factory, stay_factory
):
    author_small, _ = _create_populated_trip(
        user_factory,
        trip_factory,
        event_factory,
        stay_factory,
        num_days=2,
        num_events=1,
        num_collaborators=0,
    )
    client.force_login(author_small)
    with CaptureQueriesContext(connection) as ctx_small:
        res_small = client.get(reverse("trips:home"))
    assert res_small.status_code == 200

    author_large, _ = _create_populated_trip(
        user_factory,
        trip_factory,
        event_factory,
        stay_factory,
        num_days=5,
        num_events=8,
        num_collaborators=3,
    )
    client.force_login(author_large)
    with CaptureQueriesContext(connection) as ctx_large:
        res_large = client.get(reverse("trips:home"))
    assert res_large.status_code == 200

    assert len(ctx_large) == len(ctx_small)


def test_trip_events_list_constant_queries(
    client, user_factory, trip_factory, event_factory, stay_factory
):
    author_small, trip_small = _create_populated_trip(
        user_factory,
        trip_factory,
        event_factory,
        stay_factory,
        num_days=2,
        num_events=1,
        num_collaborators=0,
    )
    client.force_login(author_small)
    with CaptureQueriesContext(connection) as ctx_small:
        res_small = client.get(reverse("trips:trip-events-list", args=[trip_small.pk]))
    assert res_small.status_code == 200

    author_large, trip_large = _create_populated_trip(
        user_factory,
        trip_factory,
        event_factory,
        stay_factory,
        num_days=5,
        num_events=8,
        num_collaborators=0,
    )
    client.force_login(author_large)
    with CaptureQueriesContext(connection) as ctx_large:
        res_large = client.get(reverse("trips:trip-events-list", args=[trip_large.pk]))
    assert res_large.status_code == 200

    assert len(ctx_large) == len(ctx_small)


def test_trip_events_map_no_duplicate_queries(
    client, user_factory, trip_factory, event_factory, stay_factory
):
    author, trip = _create_populated_trip(
        user_factory,
        trip_factory,
        event_factory,
        stay_factory,
        num_days=3,
        num_events=4,
        num_collaborators=0,
    )
    client.force_login(author)
    with CaptureQueriesContext(connection) as ctx:
        res = client.get(reverse("trips:trip-events-map", args=[trip.pk]))
    assert res.status_code == 200
    # 1 query for trip.days prefetch + 1 query in _build_map_events_context
    day_selects = [q["sql"] for q in ctx if 'FROM "trips_day"' in q["sql"]]
    assert len(day_selects) <= 2


def test_build_expense_summary_no_duplicate_queries(user_factory, trip_factory):
    author = user_factory()
    trip = trip_factory(author=author, expenses_enabled=True)
    p1 = ExpenseParticipant.objects.create(trip=trip, user=author, name_snapshot="A")
    p2 = ExpenseParticipant.objects.create(trip=trip, name_snapshot="B")
    exp = Expense.objects.create(
        trip=trip,
        payer=p1,
        amount=Decimal("20.00"),
        title="Dinner",
        date=trip.start_date,
    )
    ExpenseShare.objects.create(expense=exp, participant=p1)
    ExpenseShare.objects.create(expense=exp, participant=p2)

    with CaptureQueriesContext(connection) as ctx:
        summary = build_expense_summary(trip)
    assert summary["total"] == Decimal("20.00")

    participant_selects = [
        q["sql"] for q in ctx if 'FROM "trips_expenseparticipant"' in q["sql"]
    ]
    assert len(participant_selects) == 1
    expense_selects = [
        q["sql"] for q in ctx if 'FROM "trips_expense"' in q["sql"]
    ]
    # Only _load_expenses (plus shares prefetch) and totals_by_day; no extra Sum aggregate
    assert len(expense_selects) <= 2


def test_attachments_card_no_redundant_target_queries(
    client, user_factory, trip_factory, event_factory, stay_factory
):
    author, trip = _create_populated_trip(
        user_factory,
        trip_factory,
        event_factory,
        stay_factory,
        num_days=2,
        num_events=2,
        num_collaborators=0,
    )
    client.force_login(author)
    with CaptureQueriesContext(connection) as ctx:
        res = client.get(reverse("trips:attachments-card", args=[trip.pk]))
    assert res.status_code == 200

    stay_selects = [q["sql"] for q in ctx if 'FROM "trips_stay"' in q["sql"]]
    event_selects = [q["sql"] for q in ctx if 'FROM "trips_event"' in q["sql"]]
    assert len(stay_selects) == 1
    assert len(event_selects) == 1

    modal_res = client.get(
        reverse("trips:attachment-upload-modal", args=[trip.pk, "event"])
    )
    assert modal_res.status_code == 200


def test_export_trip_ical_single_day_query(
    client, user_factory, trip_factory, event_factory, stay_factory
):
    author, trip = _create_populated_trip(
        user_factory,
        trip_factory,
        event_factory,
        stay_factory,
        num_days=3,
        num_events=2,
        num_collaborators=0,
    )
    with CaptureQueriesContext(connection) as ctx:
        res = client.get(reverse("trips:trip-ical", args=[trip.calendar_token]))
    assert res.status_code == 200

    day_selects = [q["sql"] for q in ctx if 'FROM "trips_day"' in q["sql"]]
    assert len(day_selects) == 1
