from datetime import date, timedelta

import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.urls import reverse

from suggestions.models import AICredentials
from tests.accounts.factories import UserFactory
from tests.trips.factories import TripFactory
from trips.context_processors import navigation
from trips.models import Trip

pytestmark = pytest.mark.django_db


def test_navigation_anonymous_and_missing_user():
    rf = RequestFactory()
    request_no_user = rf.get("/")
    assert navigation(request_no_user) == {
        "nav_trips_count": 0,
        "nav_in_progress_trip": None,
        "nav_wizard_available": False,
    }

    request_anon = rf.get("/")
    request_anon.user = AnonymousUser()
    assert navigation(request_anon) == {
        "nav_trips_count": 0,
        "nav_in_progress_trip": None,
        "nav_wizard_available": False,
    }


def test_navigation_authenticated_counts_and_in_progress_trip():
    user = UserFactory()
    other_user = UserFactory()

    today = date.today()
    future_start = today + timedelta(days=30)
    future_end = today + timedelta(days=33)

    # Owned active trip (should count, not in progress)
    TripFactory(
        author=user,
        start_date=future_start,
        end_date=future_end,
        wizard_completed=True,
    )
    # Collaborated in-progress trip (should count and be nav_in_progress_trip)
    in_progress = TripFactory(
        author=other_user,
        start_date=today,
        end_date=today + timedelta(days=2),
        wizard_completed=True,
    )
    in_progress.collaborators.add(user, through_defaults={"added_by": other_user})
    # Archived trip (excluded)
    TripFactory(
        author=user,
        start_date=future_start,
        end_date=future_end,
        status=Trip.Status.ARCHIVED,
        wizard_completed=True,
    )
    # Incomplete wizard draft (excluded)
    TripFactory(
        author=user,
        start_date=future_start,
        end_date=future_end,
        wizard_completed=False,
    )
    # Unrelated user's trip (excluded)
    TripFactory(
        author=other_user,
        start_date=future_start,
        end_date=future_end,
        wizard_completed=True,
    )

    rf = RequestFactory()
    request = rf.get("/")
    request.user = user

    ctx = navigation(request)
    assert ctx["nav_trips_count"] == 2
    assert ctx["nav_in_progress_trip"].pk == in_progress.pk
    assert ctx["nav_wizard_available"] is False

    AICredentials.objects.create(
        user=user,
        provider=AICredentials.Provider.GEMINI,
        api_key_encrypted="dummy-encrypted-key",
    )
    assert navigation(request)["nav_wizard_available"] is True


def test_navigation_constant_query_count(django_assert_num_queries):
    user = UserFactory()
    TripFactory(author=user, status=Trip.Status.IN_PROGRESS, wizard_completed=True)

    rf = RequestFactory()
    request = rf.get("/")
    request.user = user

    with django_assert_num_queries(3):
        navigation(request)

    for _ in range(10):
        TripFactory(author=user, status=Trip.Status.NOT_STARTED, wizard_completed=True)

    with django_assert_num_queries(3):
        ctx = navigation(request)
    assert ctx["nav_trips_count"] == 11


def test_shell_renders_desktop_dock_and_mobile_nav_states(client):
    today = date.today()
    user = UserFactory(is_staff=False)
    TripFactory(
        author=user,
        start_date=today + timedelta(days=30),
        end_date=today + timedelta(days=33),
        wizard_completed=True,
    )
    client.force_login(user)

    response = client.get(reverse("trips:trip-list"))
    assert response.status_code == 200
    html = response.content.decode()

    assert "<span>Trips</span>" in html
    assert 'class="p2-dock-link' in html
    assert reverse("admin:index") not in html
    assert 'class="m-bottomnav flex md:hidden"' in html
    assert 'class="is-disabled" aria-disabled="true"' in html
    assert 'class="p2-footer"' in html

    # With an IN_PROGRESS trip and staff user, Stops links to trip-detail and Admin appears
    user.is_staff = True
    user.save()
    active = TripFactory(
        author=user,
        start_date=today,
        end_date=today + timedelta(days=2),
        wizard_completed=True,
    )

    response_staff = client.get(reverse("trips:trip-list"))
    html_staff = response_staff.content.decode()
    assert "<span>Trips</span>" in html_staff
    assert reverse("admin:index") in html_staff
    assert reverse("trips:trip-detail", args=[active.pk]) in html_staff
