from datetime import date
from decimal import Decimal

import pytest
import time_machine
from django.urls import reverse

from trips.models import ChecklistItem, MainTransfer
from tests.accounts.factories import UserFactory
from tests.trips.factories import (
    ExpenseFactory,
    ExpenseParticipantFactory,
    ExperienceFactory,
    MealFactory,
    StayFactory,
    TripFactory,
)

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-05-10")
def test_home_showcase_context_values(client):
    user = UserFactory()
    trip = TripFactory(
        author=user,
        title="Milano Showcase",
        destination="Milano",
        start_date=date(2026, 5, 10),
        end_date=date(2026, 5, 12),
        wizard_completed=True,
    )
    day1 = trip.days.order_by("number").first()
    StayFactory(day=day1, name="Park Hyatt")
    ExperienceFactory(day=day1, trip=trip, name="Brera")
    MealFactory(day=day1, trip=trip, name="Trippa")
    MealFactory(day=None, trip=trip, name="Unassigned Meal")

    ChecklistItem.objects.create(trip=trip, text="Tickets", completed=True)
    ChecklistItem.objects.create(trip=trip, text="Passport", completed=False)
    payer = ExpenseParticipantFactory(trip=trip, user=user)
    ExpenseFactory(
        trip=trip,
        title="Train",
        amount=Decimal("42.50"),
        date=date(2026, 5, 10),
        payer=payer,
    )
    MainTransfer.objects.create(
        trip=trip,
        direction=MainTransfer.Direction.ARRIVAL,
        type=MainTransfer.Type.TRAIN,
        origin_code="BOL",
        destination_code="MIL",
    )

    # Create 4 other trips to verify upcoming_trips cap
    for idx in range(4):
        TripFactory(
            author=user,
            title=f"Future {idx}",
            start_date=date(2026, 6, 1 + idx),
            end_date=date(2026, 6, 3 + idx),
            wizard_completed=True,
        )

    client.force_login(user)
    response = client.get(reverse("trips:home"))
    assert response.status_code == 200

    ctx = response.context
    assert ctx["experiences_count"] == 1
    assert ctx["meals_count"] == 2
    assert ctx["unpaired_count"] == 1
    assert ctx["stays_count"] == 1
    assert ctx["stays_names"] == ["Park Hyatt"]
    assert ctx["checklist_done"] == 1
    assert ctx["checklist_total"] == 2
    assert ctx["expenses_total"] == Decimal("42.50")
    assert ctx["in_progress_day"].pk == day1.pk
    assert len(ctx["upcoming_trips"]) == 4


def test_home_showcase_empty_state(client):
    user = UserFactory()
    client.force_login(user)

    response = client.get(reverse("trips:home"))
    assert response.status_code == 200
    assert response.context["featured_trip"] is None
    assert response.context["experiences_count"] == 0
    assert response.context["upcoming_trips"] == []
