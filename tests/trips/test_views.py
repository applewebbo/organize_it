import datetime
import tempfile
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
import time_machine
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from pytest_django.asserts import assertTemplateUsed

from accounts.models import Profile
from tests.test import TestCase
from tests.trips.factories import (
    EventFactory,
    ExperienceFactory,
    MainTransferFactory,
    MealFactory,
    StayFactory,
    TripFactory,
)
from trips.models import Link, MainTransfer, TripCollaboration

pytestmark = pytest.mark.django_db


class TestHomeView(TestCase):
    def test_get(self):
        response = self.get("trips:home")
        self.response_200(response)
        assertTemplateUsed(response, "trips/index.html")

    def test_get_with_authenticated_user(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        assert (
            response.context["latest_trip"] == trip
            or trip in response.context["other_trips"]
        )

    @time_machine.travel("2026-01-15")
    def test_get_with_latest_trip(self):
        user = self.make_user("user")
        # With time frozen at 2026-01-15, create trips with specific statuses
        trip1 = TripFactory(
            author=user,
            status=1,
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 10),
        )  # NOT_STARTED (in future)
        trip2 = TripFactory(
            author=user,
            status=3,
            start_date=date(2026, 1, 10),
            end_date=date(2026, 1, 20),
        )  # IN_PROGRESS (includes today)

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        assert response.context["latest_trip"] == trip2
        assert trip1 in response.context["other_trips"]

    def test_get_with_fav_trip(self):
        user = self.make_user("user")
        fav_trip = TripFactory(author=user)
        user.profile.fav_trip = fav_trip
        user.profile.save()

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        assert response.context["fav_trip"] == fav_trip
        assert response.context["latest_trip"] is None

    def test_get_with_fav_trip_and_days(self):
        user = self.make_user("user")
        start = date.today() + timedelta(days=10)
        fav_trip = TripFactory(
            author=user, start_date=start, end_date=start + timedelta(days=2)
        )
        user.profile.fav_trip = fav_trip
        user.profile.save()

        day = fav_trip.days.first()
        ExperienceFactory(day=day, trip=fav_trip)

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        assert response.context["fav_trip"] == fav_trip
        assert len(response.context["fav_trip"].days.all()) == 3
        assert response.context["in_progress_day"] == day
        assert "Next in" in response.content.decode()

    def test_get_with_fav_trip_without_dates(self):
        user = self.make_user("user")
        fav_trip = TripFactory(author=user, start_date=None, end_date=None)
        user.profile.fav_trip = fav_trip
        user.profile.save()

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        assert response.context["fav_trip"] == fav_trip
        assert response.context["in_progress_day"] is None

    def test_home_query_count_is_stable_with_more_events(self):
        """N+1 guard: home query count must not grow with events/stays per day."""

        def count_queries(username, meals_per_day):
            user = self.make_user(username)
            fav_trip = TripFactory(
                author=user, start_date=date(2024, 1, 1), end_date=date(2024, 1, 4)
            )
            user.profile.fav_trip = fav_trip
            user.profile.save()
            for day in fav_trip.days.all():
                StayFactory(day=day)
                for _ in range(meals_per_day):
                    MealFactory(day=day, trip=fav_trip)
            with self.login(user):
                with CaptureQueriesContext(connection) as ctx:
                    self.get("trips:home")
            return len(ctx.captured_queries)

        baseline = count_queries("user_small", meals_per_day=1)
        scaled = count_queries("user_large", meals_per_day=4)
        assert scaled == baseline, (
            f"N+1 detected: {baseline} queries with 1 meal/day vs "
            f"{scaled} with 4 meals/day"
        )

    def test_home_does_not_requery_days_for_first_last(self):
        """Home must reuse prefetched days instead of re-querying first/last day."""
        user = self.make_user("user")
        fav_trip = TripFactory(
            author=user, start_date=date(2024, 1, 1), end_date=date(2024, 1, 4)
        )
        user.profile.fav_trip = fav_trip
        user.profile.save()

        with self.login(user):
            with CaptureQueriesContext(connection) as ctx:
                response = self.get("trips:home")

        self.response_200(response)
        day_queries = sum(
            1 for q in ctx.captured_queries if 'FROM "trips_day"' in q["sql"]
        )
        assert day_queries == 1, f"expected 1 trips_day query, got {day_queries}"

    def test_get_with_unpaired_events(self):

        from trips.models import Experience

        user = self.make_user("user")
        trip = TripFactory(author=user)
        unpaired_event = Experience.objects.create(
            trip=trip,
            day=None,
            name="Test Event",
            address="Test Address",
            city=trip.destination,
        )

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        assert unpaired_event.event_ptr in response.context["unpaired_events"]

    def test_get_excludes_archived_trips(self):
        user = self.make_user("user")
        TripFactory(author=user, status=5)  # ARCHIVED

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        assert response.context["latest_trip"] is None
        assert len(response.context["other_trips"]) == 0

    def test_get_with_no_profile(self):
        user = self.make_user("user")
        user.profile.delete()

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)

    def test_get_authenticated_user_without_trips_shows_empty_state(self):
        """Test that authenticated user without trips sees empty state and quick guide"""
        user = self.make_user("user")

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        # Verify context shows no trips
        assert response.context["latest_trip"] is None
        assert response.context["fav_trip"] is None
        assert len(response.context["other_trips"]) == 0

        # Verify empty state content is present
        content = response.content.decode()
        assert (
            "Ready for your next adventure?" in content
            or "Pronto per la tua prossima avventura?" in content
        )
        assert (
            "Create Your First Trip" in content
            or "Crea il Tuo Primo Viaggio" in content
        )

        # Verify quick guide sections are present
        assert "How It Works" in content or "Come Funziona" in content
        assert "Trips" in content or "Viaggi" in content
        assert "Days" in content or "Giorni" in content
        assert "Stays" in content or "Soggiorni" in content
        assert "Experiences" in content or "Esperienze" in content
        assert "Meals" in content or "Pasti" in content

    def test_empty_state_cta_button_redirects_to_trip_creation(self):
        """Test that the CTA button in empty state links to trip creation"""
        user = self.make_user("user")

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        content = response.content.decode()
        trip_create_url = reverse("trips:trip-create")
        assert trip_create_url in content

    def test_authenticated_user_with_trips_hides_guide_by_default(self):
        """Test that guide is hidden by default for users with trips"""
        user = self.make_user("user")
        TripFactory(author=user)

        with self.login(user):
            response = self.get("trips:home")

        self.response_200(response)
        assert response.context["show_guide"] is False
        content = response.content.decode()
        # Guide should not be visible
        assert "How It Works" not in content and "Come Funziona" not in content

    def test_toggle_guide_view(self):
        """Test that toggle guide view changes session state"""
        user = self.make_user("user")
        TripFactory(author=user)

        with self.login(user):
            # Initially guide is hidden (False)
            session = self.client.session
            assert session.get("show_guide", False) is False

            # Toggle to show guide
            response = self.post("trips:toggle-guide")
            self.response_204(response)

            # Check session state changed
            session = self.client.session
            assert session.get("show_guide") is True

            # Toggle again to hide guide
            response = self.post("trips:toggle-guide")
            self.response_204(response)

            # Check session state changed back
            session = self.client.session
            assert session.get("show_guide") is False

    def test_guide_visibility_respects_session_state(self):
        """Test that guide visibility changes based on session state"""
        user = self.make_user("user")
        TripFactory(author=user)

        with self.login(user):
            # Set session to show guide
            session = self.client.session
            session["show_guide"] = True
            session.save()

            # Get home page
            response = self.get("trips:home")

            self.response_200(response)
            assert response.context["show_guide"] is True
            content = response.content.decode()
            # Guide should be visible
            assert "How It Works" in content or "Come Funziona" in content

    def test_toggle_guide_with_get_request(self):
        """Test that toggle guide with GET request returns 204 without changing state"""
        user = self.make_user("user")
        TripFactory(author=user)

        with self.login(user):
            # Set initial state
            session = self.client.session
            session["show_guide"] = False
            session.save()

            # GET request should return 204 but not change state
            response = self.get("trips:toggle-guide")
            self.response_204(response)

            # State should remain unchanged
            session = self.client.session
            assert session.get("show_guide", False) is False


class TestTripListView(TestCase):
    def test_get(self):
        user = self.make_user("user")

        with self.login(user):
            response = self.get("trips:trip-list")

        self.response_200(response)
        assertTemplateUsed(response, "trips/trip-list.html")

    def test_trips(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)
        archived_trip = TripFactory(author=user, status=5)

        with self.login(user):
            response = self.get("trips:trip-list")

        assert trip in response.context["active_trips"]
        assert archived_trip in response.context["archived_trips"]

    def test_htmx_get(self):
        user = self.make_user("user")

        with self.login(user):
            response = self.get("trips:trip-list", extra={"HTTP_HX-Request": "true"})

        self.response_200(response)
        assert "trips/trip-list.html" not in [t.name for t in response.templates]

    def test_shows_wizard_draft_card(self):
        user = self.make_user("user")
        draft = TripFactory(author=user, wizard_completed=False, title="Draft Trip")

        with self.login(user):
            response = self.get("trips:trip-list")

        assert response.context["wizard_draft"] == draft
        content = response.content.decode()
        assert "Draft Trip" in content
        assert f"/trips/wizard/{draft.pk}/resume/" in content

    @time_machine.travel("2026-06-24")
    def test_trip_list_query_count_is_stable_with_more_trips(self):
        """N+1 guard: trips list query count must not grow with the number of trips."""

        def count_queries(username, n):
            user = self.make_user(username)
            owner = self.make_user(f"{username}_owner")
            for _ in range(n):
                # Own in-progress trip triggers the trip_current_day_weather tag
                TripFactory(
                    author=user,
                    start_date=date(2026, 6, 23),
                    end_date=date(2026, 6, 26),
                )
                # Shared trip renders the author's profile
                shared = TripFactory(author=owner)
                TripCollaboration.objects.create(
                    trip=shared, user=user, color="green", added_by=owner
                )
            with self.login(user):
                with CaptureQueriesContext(connection) as ctx:
                    self.get("trips:trip-list")
            return len(ctx.captured_queries)

        baseline = count_queries("user_small", 1)
        scaled = count_queries("user_large", 4)
        assert scaled == baseline, (
            f"N+1 detected: {baseline} queries with 1 trip vs {scaled} with 4"
        )

    def test_trip_list_sorted_by_date_desc_default(self):
        """Test trip list uses date_desc sorting by default"""
        user = self.make_user("user")
        trip1 = TripFactory(author=user, title="Alpha", start_date=date(2026, 3, 1))
        trip2 = TripFactory(author=user, title="Beta", start_date=date(2026, 1, 1))
        trip3 = TripFactory(author=user, title="Gamma", start_date=date(2026, 2, 1))

        with self.login(user):
            response = self.get("trips:trip-list")

        self.response_200(response)
        active_trips = list(response.context["active_trips"])
        assert active_trips == [trip1, trip3, trip2]  # sorted by start_date desc

    def test_trip_list_sorted_by_date_asc(self):
        """Test trip list sorting by date ascending"""
        user = self.make_user("user")
        trip1 = TripFactory(author=user, title="Alpha", start_date=date(2025, 3, 1))
        trip2 = TripFactory(author=user, title="Beta", start_date=date(2025, 1, 1))
        trip3 = TripFactory(author=user, title="Gamma", start_date=date(2025, 2, 1))

        with self.login(user):
            response = self.get("trips:trip-list", data={"sort": "date_asc"})

        self.response_200(response)
        active_trips = list(response.context["active_trips"])
        assert active_trips == [trip2, trip3, trip1]  # sorted by start_date asc

    def test_trip_list_sorted_by_date_desc(self):
        """Test trip list sorting by date descending"""
        user = self.make_user("user")
        trip1 = TripFactory(author=user, title="Alpha", start_date=date(2025, 3, 1))
        trip2 = TripFactory(author=user, title="Beta", start_date=date(2025, 1, 1))
        trip3 = TripFactory(author=user, title="Gamma", start_date=date(2025, 2, 1))

        with self.login(user):
            response = self.get("trips:trip-list", data={"sort": "date_desc"})

        self.response_200(response)
        active_trips = list(response.context["active_trips"])
        assert active_trips == [trip1, trip3, trip2]  # sorted by start_date desc

    def test_trip_list_sorted_by_name_asc(self):
        """Test trip list sorting by name ascending"""
        user = self.make_user("user")
        trip1 = TripFactory(author=user, title="Gamma Trip")
        trip2 = TripFactory(author=user, title="Alpha Trip")
        trip3 = TripFactory(author=user, title="Beta Trip")

        with self.login(user):
            response = self.get("trips:trip-list", data={"sort": "name_asc"})

        self.response_200(response)
        active_trips = list(response.context["active_trips"])
        assert active_trips == [trip2, trip3, trip1]  # sorted by title asc

    def test_trip_list_sorted_by_name_desc(self):
        """Test trip list sorting by name descending"""
        user = self.make_user("user")
        trip1 = TripFactory(author=user, title="Gamma Trip")
        trip2 = TripFactory(author=user, title="Alpha Trip")
        trip3 = TripFactory(author=user, title="Beta Trip")

        with self.login(user):
            response = self.get("trips:trip-list", data={"sort": "name_desc"})

        self.response_200(response)
        active_trips = list(response.context["active_trips"])
        assert active_trips == [trip1, trip3, trip2]  # sorted by title desc

    def test_trip_list_sorting_applies_to_archived(self):
        """Test that sorting query param applies to archived trips too"""
        user = self.make_user("user")
        archived1 = TripFactory(author=user, status=5, title="Zulu")
        archived2 = TripFactory(author=user, status=5, title="Alpha")

        with self.login(user):
            response = self.get(
                "trips:trip-list", data={"filter": "archived", "sort": "name_asc"}
            )

        self.response_200(response)
        archived_trips = list(response.context["archived_trips"])
        assert archived_trips == [archived2, archived1]  # sorted by title asc

    def test_trip_list_with_none_start_dates(self):
        """Test trip list sorting handles None start_dates gracefully"""
        user = self.make_user("user")
        TripFactory(author=user, title="Alpha", start_date=None)
        TripFactory(author=user, title="Beta", start_date=date(2025, 1, 1))

        with self.login(user):
            response = self.get("trips:trip-list", data={"sort": "date_asc"})

        self.response_200(response)
        assert response.status_code == 200

    def test_trip_list_filters_and_bento_split(self):
        """Filter pills compute counts and split top_active_trips vs table_rows."""
        user = self.make_user("user")
        owner = self.make_user("owner")
        for i in range(4):
            TripFactory(
                author=user,
                title=f"Active {i}",
                start_date=date(2026, 5, i + 1),
            )
        archived = TripFactory(author=user, status=5, title="Old Trip")
        draft = TripFactory(author=user, wizard_completed=False, title="AI Draft")
        shared = TripFactory(author=owner, title="Shared Trip")
        TripCollaboration.objects.create(
            trip=shared, user=user, color="blue", added_by=owner
        )

        with self.login(user):
            res_all = self.get("trips:trip-list")
            res_active = self.get("trips:trip-list", data={"filter": "active"})
            res_shared = self.get("trips:trip-list", data={"filter": "shared"})
            res_draft = self.get("trips:trip-list", data={"filter": "draft"})
            res_archived = self.get("trips:trip-list", data={"filter": "archived"})

        assert res_all.context["all_count"] == 7
        assert res_all.context["active_count"] == 4
        assert res_all.context["shared_count"] == 1
        assert res_all.context["draft_count"] == 1
        assert res_all.context["archived_count"] == 1
        assert len(res_all.context["top_active_trips"]) == 3
        assert (
            len(res_all.context["table_rows"]) == 4
        )  # draft + 1 active + 1 shared + 1 archived

        assert len(res_active.context["top_active_trips"]) == 3
        assert len(res_active.context["table_rows"]) == 1

        assert res_shared.context["top_active_trips"] == []
        assert [r["trip"] for r in res_shared.context["table_rows"]] == [shared]

        assert res_draft.context["top_active_trips"] == []
        assert [r["trip"] for r in res_draft.context["table_rows"]] == [draft]

        assert res_archived.context["top_active_trips"] == []
        assert [r["trip"] for r in res_archived.context["table_rows"]] == [archived]

    def test_trip_list_annotations(self):
        """Trip annotations compute events, stays, transfer, expenses, and collaborators."""
        from decimal import Decimal

        from trips.models import Expense, ExpenseParticipant, MainTransfer

        user = self.make_user("user")
        trip = TripFactory(
            author=user,
            start_date=date(2026, 6, 1),
            end_date=date(2026, 6, 3),
            expenses_enabled=True,
        )
        stay = StayFactory(author=user)
        days = list(trip.days.all())
        days[0].stay = stay
        days[1].stay = stay
        days[0].save()
        days[1].save()
        ExperienceFactory(trip=trip, day=days[0])
        ExperienceFactory(trip=trip, day=days[1])
        MainTransfer.objects.create(
            trip=trip,
            type=MainTransfer.Type.TRAIN,
            direction=MainTransfer.Direction.ARRIVAL,
            origin_name="Roma",
            destination_name="Milano",
        )
        payer = ExpenseParticipant.objects.create(trip=trip, user=user)
        Expense.objects.create(
            trip=trip,
            title="Tickets",
            amount=Decimal("45.00"),
            date=date(2026, 6, 1),
            payer=payer,
            created_by=user,
        )
        Expense.objects.create(
            trip=trip,
            title="Dinner",
            amount=Decimal("55.00"),
            date=date(2026, 6, 2),
            payer=payer,
            created_by=user,
        )

        with self.login(user):
            response = self.get("trips:trip-list")

        annotated = response.context["top_active_trips"][0]
        assert annotated.events_count == 2
        assert annotated.distinct_stays_count == 1
        assert annotated.arrival_transfer_type == MainTransfer.Type.TRAIN
        assert annotated.expenses_total == Decimal("100.00")
        assert annotated.collaborators_count == 0

    def test_trip_list_invalid_filter_and_sort_fallback(self):
        """Invalid filter and sort params fall back to 'all' and 'date_desc'."""
        user = self.make_user("user")
        with self.login(user):
            response = self.get(
                "trips:trip-list", data={"filter": "bogus", "sort": "bogus"}
            )

        self.response_200(response)
        assert response.context["trip_filter"] == "all"
        assert response.context["sort"] == "date_desc"

    def test_shared_trips_appear_in_context(self):
        """Collaborated trips appear in shared_trips context, not active_trips"""
        from trips.models import TripCollaboration

        owner = self.make_user("owner")
        collab_user = self.make_user("collab")
        shared_trip = TripFactory(author=owner, status=1)
        TripCollaboration.objects.create(
            trip=shared_trip, user=collab_user, color="blue", added_by=owner
        )

        with self.login(collab_user):
            response = self.get("trips:trip-list")

        self.response_200(response)
        assert shared_trip in response.context["shared_trips"]
        assert shared_trip not in response.context["active_trips"]

    def test_shared_trips_empty_when_no_collaborations(self):
        """shared_trips is empty when user has no collaborated trips"""
        user = self.make_user("user")
        TripFactory(author=user)

        with self.login(user):
            response = self.get("trips:trip-list")

        self.response_200(response)
        assert not response.context["shared_trips"].exists()

    def test_shared_archived_trips_not_in_shared_trips(self):
        """Archived collaborated trips do not appear in shared_trips section"""
        from trips.models import TripCollaboration

        owner = self.make_user("owner")
        collab_user = self.make_user("collab")
        archived_shared = TripFactory(author=owner, status=5)
        TripCollaboration.objects.create(
            trip=archived_shared, user=collab_user, color="green", added_by=owner
        )

        with self.login(collab_user):
            response = self.get("trips:trip-list")

        self.response_200(response)
        assert archived_shared not in response.context["shared_trips"]


class TestTripDetailView(TestCase):
    """Test cases for trip detail view"""

    def test_get_trip_detail_not_found(self):
        """Test 404 response for non-existent trip"""
        user = self.make_user("user")

        with self.login(user):
            response = self.get("trips:trip-detail", pk=99999)

        self.response_404(response)

    def test_get_trip_detail_with_htmx(self):
        """Test that trip detail returns partial template with HTMX request"""
        user = self.make_user("user")
        trip = TripFactory(author=user)

        with self.login(user):
            response = self.get(
                "trips:trip-detail", pk=trip.pk, extra={"HTTP_HX-Request": "true"}
            )

        self.response_200(response)
        assertTemplateUsed(response, "trips/includes/day.html")
        assert response.context["trip"] == trip

    def test_get_trip_detail_without_htmx(self):
        """Test that trip detail returns full template without HTMX request"""
        user = self.make_user("user")
        trip = TripFactory(author=user)

        with self.login(user):
            response = self.get("trips:trip-detail", pk=trip.pk)

        self.response_200(response)
        assertTemplateUsed(response, "trips/trip-detail.html")
        assert response.context["trip"] == trip

    def test_get_trip_detail_with_htmx_unpaired_target(self):
        """HTMX requests targeting unpaired-events-card return the unpaired partial."""
        user = self.make_user("user")
        trip = TripFactory(author=user)

        with self.login(user):
            response = self.get(
                "trips:trip-detail",
                pk=trip.pk,
                extra={
                    "HTTP_HX-Request": "true",
                    "HTTP_HX-Target": "unpaired-events-card",
                },
            )

        self.response_200(response)
        assertTemplateUsed(response, "trips/includes/unpaired-events-card.html")

    def test_get_trip_detail_renders_counts_route_strip_and_links(self):
        """Trip detail computes experience/meal counts and renders route strip and aside."""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()
        ExperienceFactory(day=day, trip=trip)
        MealFactory(day=day, trip=trip)
        link = Link.objects.create(
            title="Museum", url="https://example.com", author=user
        )
        trip.links.add(link)

        with self.login(user):
            response = self.get("trips:trip-detail", pk=trip.pk)

        self.response_200(response)
        assert response.context["experiences_count"] == 1
        assert response.context["meals_count"] == 1
        html = response.content.decode()
        assert "detail-actions" in html
        assert "route-strip" in html
        assert "detail-aside" in html
        assert "https://example.com" in html

    def test_get_trip_detail_renders_itinerary_toolbar_filters_and_event_dropdown(self):
        """Trip detail renders unified toolbar, persistent filter bar, and spine rows."""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()
        exp = ExperienceFactory(day=day, trip=trip, name="Brera Gallery")
        ExperienceFactory(day=None, trip=trip, name="Unpaired Spot")

        with self.login(user):
            response = self.get("trips:trip-detail", pk=trip.pk)

        self.response_200(response)
        html = response.content.decode()
        assert "detail-toolbar" in html
        assert "detail-filters" in html
        assert "day-pills" in html
        assert "kind-pills" in html
        assert 'data-day-filter="unassigned"' in html
        assert "day-card" in html
        assert "itinerary-spine" in html
        assert "node-row" in html
        assert self.reverse("trips:event-unpair", pk=exp.pk) in html
        assert self.reverse("trips:event-notes", event_id=exp.pk) in html
        assert self.reverse("trips:enrich-event", event_id=exp.pk) in html

    def test_ai_suggestions_menu_hidden_when_disabled(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)
        with self.login(user):
            response = self.get("trips:trip-detail", pk=trip.pk)
        assert response.context["ai_suggestions_enabled"] is False
        assert "AI suggestions" not in response.content.decode()

    def test_ai_suggestions_menu_shown_when_enabled(self):
        user = self.make_user("user")
        Profile.objects.filter(user=user).update(ai_suggestions_enabled=True)
        trip = TripFactory(author=user)
        with self.login(user):
            response = self.get("trips:trip-detail", pk=trip.pk)
        assert response.context["ai_suggestions_enabled"] is True
        assert "AI suggestions" in response.content.decode()

    def test_shared_key_notice_shown_to_collaborator(self):
        from tests.suggestions.factories import AICredentialsFactory

        owner = self.make_user("owner@example.com")
        AICredentialsFactory(user=owner, share_with_collaborators=True)
        collaborator = self.make_user("collab@example.com")
        trip = TripFactory(author=owner)
        TripCollaboration.objects.create(
            trip=trip, user=collaborator, color="blue", added_by=owner
        )
        with self.login(collaborator):
            response = self.get("trips:trip-detail", pk=trip.pk)
        assert response.context["show_shared_key_notice"] is True
        assert "shared-key-notice" in response.content.decode()

    def test_shared_key_notice_hidden_for_author(self):
        from tests.suggestions.factories import AICredentialsFactory

        owner = self.make_user("owner@example.com")
        AICredentialsFactory(user=owner, share_with_collaborators=True)
        trip = TripFactory(author=owner)
        with self.login(owner):
            response = self.get("trips:trip-detail", pk=trip.pk)
        assert response.context["show_shared_key_notice"] is False
        assert "shared-key-notice" not in response.content.decode()

    def test_trip_detail_query_count_is_stable_with_more_events(self):
        """N+1 guard: trip-detail query count must not grow with events/stays."""

        def count_queries(username, meals_per_day):
            user = self.make_user(username)
            trip = TripFactory(
                author=user, start_date=date(2024, 1, 1), end_date=date(2024, 1, 4)
            )
            for day in trip.days.all():
                StayFactory(day=day)
                for _ in range(meals_per_day):
                    MealFactory(day=day, trip=trip)
            with self.login(user):
                with CaptureQueriesContext(connection) as ctx:
                    self.get("trips:trip-detail", pk=trip.pk)
            return len(ctx.captured_queries)

        baseline = count_queries("user_small", meals_per_day=1)
        scaled = count_queries("user_large", meals_per_day=4)
        assert scaled == baseline, (
            f"N+1 detected: {baseline} queries with 1 meal/day vs "
            f"{scaled} with 4 meals/day"
        )

    def test_trip_detail_fetches_transfers_in_single_query(self):
        """Transfers must be fetched in one query with the connection joined."""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        MainTransferFactory(trip=trip, direction=MainTransfer.Direction.ARRIVAL)
        MainTransferFactory(trip=trip, direction=MainTransfer.Direction.DEPARTURE)

        with self.login(user):
            with CaptureQueriesContext(connection) as ctx:
                response = self.get("trips:trip-detail", pk=trip.pk)

        self.response_200(response)
        sqls = [q["sql"] for q in ctx.captured_queries]
        transfer_q = sum(1 for s in sqls if 'FROM "trips_main_transfer"' in s)
        conn_q = sum(1 for s in sqls if 'FROM "trips_main_transfer_connection"' in s)
        assert transfer_q == 1, f"expected 1 transfer query, got {transfer_q}"
        assert conn_q == 0, f"expected connection joined, got {conn_q} queries"

    def test_home_transfer_context_without_main_transfers(self):
        """from_home_* and to_home_* are in context when no main transfers."""
        from accounts.models import Profile

        user = self.make_user("user")
        trip = TripFactory(author=user)
        Profile.objects.filter(user=user).update(
            home_address_latitude=44.0, home_address_longitude=8.0
        )

        with self.login(user):
            response = self.get("trips:trip-detail", pk=trip.pk)

        self.response_200(response)
        assert "from_home_duration" in response.context
        assert "to_home_duration" in response.context
        assert "from_home_destination" in response.context
        assert "to_home_destination" in response.context

    def test_home_transfer_context_none_when_arrival_transfer_present(self):
        """from_home_* are None when an ARRIVAL MainTransfer exists."""
        from trips.models import MainTransfer

        user = self.make_user("user")
        trip = TripFactory(author=user)
        MainTransferFactory(trip=trip, direction=MainTransfer.Direction.ARRIVAL)

        with self.login(user):
            response = self.get("trips:trip-detail", pk=trip.pk)

        self.response_200(response)
        assert response.context["from_home_duration"] is None
        assert response.context["from_home_distance"] is None
        assert response.context["from_home_destination"] is None

    def test_home_transfer_context_none_when_departure_transfer_present(self):
        """to_home_* are None when a DEPARTURE MainTransfer exists."""
        from trips.models import MainTransfer

        user = self.make_user("user")
        trip = TripFactory(author=user)
        MainTransferFactory(trip=trip, direction=MainTransfer.Direction.DEPARTURE)

        with self.login(user):
            response = self.get("trips:trip-detail", pk=trip.pk)

        self.response_200(response)
        assert response.context["to_home_duration"] is None
        assert response.context["to_home_distance"] is None
        assert response.context["to_home_destination"] is None


class TestDayDetailView(TestCase):
    """Test cases for day detail view"""

    def test_get_day_detail_success(self):
        """Test successful retrieval of day detail"""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()
        event = EventFactory(day=day)

        with self.login(user):
            response = self.get("trips:day-detail", pk=day.pk)

        self.response_200(response)
        assertTemplateUsed(response, "trips/includes/day.html")
        assert day.events.first() == event
        assert "day" in response.context
        assert response.context["day"] == day
        assert "show_map" in response.context
        assert response.context["show_map"] is False

    def test_day_detail_query_count_is_stable_with_more_events(self):
        """N+1 guard: day-detail query count must not grow with the day's events."""

        def count_queries(username, meals):
            user = self.make_user(username)
            trip = TripFactory(
                author=user, start_date=date(2024, 1, 1), end_date=date(2024, 1, 2)
            )
            day = trip.days.first()
            for _ in range(meals):
                MealFactory(day=day, trip=trip)
            with self.login(user):
                with CaptureQueriesContext(connection) as ctx:
                    self.get("trips:day-detail", pk=day.pk)
            return len(ctx.captured_queries)

        baseline = count_queries("user_small", meals=1)
        scaled = count_queries("user_large", meals=5)
        assert scaled == baseline, (
            f"N+1 detected: {baseline} queries with 1 meal vs {scaled} with 5 meals"
        )

    def test_get_day_detail_with_map_preference(self):
        """Test day detail respects user's map view preference"""
        user = self.make_user("user")
        user.profile.default_map_view = "map"
        user.profile.save()
        trip = TripFactory(author=user)
        day = trip.days.first()
        EventFactory(day=day, latitude=45.4773, longitude=9.1815)

        with self.login(user):
            response = self.get("trips:day-detail", pk=day.pk)

        self.response_200(response)
        assert response.context["show_map"] is True
        assert "map" in response.context
        assert "locations" in response.context

    def test_get_day_detail_with_forced_view_parameter(self):
        """Test day detail with ?view=map query parameter overrides user preference"""
        user = self.make_user("user")
        user.profile.default_map_view = "list"
        user.profile.save()
        trip = TripFactory(author=user)
        day = trip.days.first()

        with self.login(user):
            response = self.get("trips:day-detail", pk=day.pk, data={"view": "map"})

        self.response_200(response)
        assert response.context["show_map"] is True

    def test_get_day_detail_map_with_stay_spanning_days(self):
        """Test day detail map view with stay spanning multiple days"""
        user = self.make_user("user")
        user.profile.default_map_view = "map"
        user.profile.save()
        trip = TripFactory(
            author=user,
            start_date=datetime.date.today(),
            end_date=datetime.date.today() + datetime.timedelta(days=2),
        )
        stay = StayFactory(latitude=45.4773, longitude=9.1815)
        day1 = trip.days.first()
        day2 = trip.days.all()[1]
        day1.stay = stay
        day1.save()
        day2.stay = stay
        day2.save()
        EventFactory(day=day2, trip=trip, latitude=45.4773, longitude=9.1815)

        with self.login(user):
            response = self.get("trips:day-detail", pk=day2.pk)

        self.response_200(response)
        assert response.context["show_map"] is True
        assert "locations" in response.context
        assert "first_day" not in response.context["locations"]

    def test_get_day_detail_map_with_different_stays(self):
        """Test day detail map view with different stays on consecutive days"""
        user = self.make_user("user")
        user.profile.default_map_view = "map"
        user.profile.save()
        trip = TripFactory(
            author=user,
            start_date=datetime.date.today(),
            end_date=datetime.date.today() + datetime.timedelta(days=2),
        )
        stay1 = StayFactory(latitude=45.4773, longitude=9.1815)
        stay2 = StayFactory(latitude=45.5, longitude=9.2)
        day1 = trip.days.first()
        day2 = trip.days.all()[1]
        trip.days.all()[2]
        day1.stay = stay1
        day1.save()
        day2.stay = stay2
        day2.save()
        EventFactory(day=day2, trip=trip, latitude=45.4773, longitude=9.1815)

        with self.login(user):
            response = self.get("trips:day-detail", pk=day2.pk)

        self.response_200(response)
        assert response.context["show_map"] is True
        assert "locations" in response.context
        assert "next_day_stay" in response.context["locations"]
        # day3 has no stay, so next_day_stay should be None
        assert response.context["locations"]["next_day_stay"] is None

    def test_get_day_detail_map_without_next_day_stay(self):
        """Test day detail map view when next day has no stay"""
        user = self.make_user("user")
        user.profile.default_map_view = "map"
        user.profile.save()
        trip = TripFactory(
            author=user,
            start_date=datetime.date.today(),
            end_date=datetime.date.today() + datetime.timedelta(days=1),
        )
        stay = StayFactory(latitude=45.4773, longitude=9.1815)
        day1 = trip.days.first()
        day1.stay = stay
        day1.save()
        EventFactory(day=day1, trip=trip, latitude=45.4773, longitude=9.1815)

        with self.login(user):
            response = self.get("trips:day-detail", pk=day1.pk)

        self.response_200(response)
        assert response.context["show_map"] is True
        assert "locations" in response.context
        assert response.context["locations"]["next_day_stay"] is None

    def test_get_day_detail_map_with_next_day_different_stay(self):
        """Test day detail map view when next day has a different stay"""
        user = self.make_user("user")
        user.profile.default_map_view = "map"
        user.profile.save()
        trip = TripFactory(
            author=user,
            start_date=datetime.date.today(),
            end_date=datetime.date.today() + datetime.timedelta(days=2),
        )
        stay1 = StayFactory(latitude=45.4773, longitude=9.1815)
        stay2 = StayFactory(latitude=45.5, longitude=9.2)
        day1 = trip.days.first()
        day2 = trip.days.all()[1]
        day1.stay = stay1
        day1.save()
        day2.stay = stay2
        day2.save()
        EventFactory(day=day1, trip=trip, latitude=45.4773, longitude=9.1815)

        with self.login(user):
            response = self.get("trips:day-detail", pk=day1.pk)

        self.response_200(response)
        assert response.context["show_map"] is True
        assert "locations" in response.context
        assert response.context["locations"]["next_day_stay"] == stay2

    def test_get_day_detail_map_with_departure_transfer(self):
        """Test day detail map view includes departure transfer on last day"""
        from trips.models import MainTransfer

        user = self.make_user("user")
        user.profile.default_map_view = "map"
        user.profile.save()
        trip = TripFactory(
            author=user,
            start_date=datetime.date.today(),
            end_date=datetime.date.today() + datetime.timedelta(days=2),
        )
        last_day = trip.days.last()
        stay = StayFactory(latitude=45.4773, longitude=9.1815)
        last_day.stay = stay
        last_day.save()

        # Create departure transfer
        departure = MainTransfer.objects.create(
            trip=trip,
            type=MainTransfer.Type.TRAIN,
            direction=MainTransfer.Direction.DEPARTURE,
            origin_name="Milano Centrale",
            origin_code="MIL",
            origin_latitude=45.4842,
            origin_longitude=9.2040,
            destination_name="Roma Termini",
            destination_code="ROM",
            destination_latitude=41.9009,
            destination_longitude=12.5028,
            start_time="15:00",
            end_time="18:30",
        )

        with self.login(user):
            response = self.get("trips:day-detail", pk=last_day.pk)

        self.response_200(response)
        assert response.context["show_map"] is True
        assert "locations" in response.context
        assert response.context["locations"]["departure_transfer"] == departure
        assert response.context["locations"]["last_day"] is True


class TestViewLogFile(TestCase):
    """
    Tests for the view_log_file function-based view.
    """

    def test_view_log_file_success(self):
        """
        Should return the content of the log file if it exists and user is staff.
        """
        log_content = "test log content"
        with tempfile.TemporaryDirectory() as tmpdirname:
            log_file_path = f"{tmpdirname}/test.log"
            with open(log_file_path, "w") as f:
                f.write(log_content)
            url = reverse("trips:log", kwargs={"filename": "test.log"})
            user = self.make_user()
            user.is_staff = True
            user.save()
            with self.login(user), override_settings(BASE_DIR=Path(tmpdirname)):
                response = self.get(url)

        assert response.status_code == 200
        assert response["Content-Type"] == "text/plain"
        assert log_content in response.content.decode()

    def test_view_log_file_not_found(self):
        """
        Should return 404 if the log file does not exist and user is staff.
        """
        with tempfile.TemporaryDirectory() as tmpdirname:
            url = reverse("trips:log", kwargs={"filename": "notfound.log"})
            user = self.make_user()
            user.is_staff = True
            user.save()
            with self.login(user), override_settings(BASE_DIR=Path(tmpdirname)):
                response = self.get(url)

        assert response.status_code == 404

    def test_view_log_file_forbidden_for_non_staff(self):
        """
        Should return 302 redirect to login for non-staff users.
        """
        log_content = "test log content"
        with tempfile.TemporaryDirectory() as tmpdirname:
            log_file_path = f"{tmpdirname}/test.log"
            with open(log_file_path, "w") as f:
                f.write(log_content)
            url = reverse("trips:log", kwargs={"filename": "test.log"})
            user = self.make_user()
            user.is_staff = False
            user.save()
            with self.login(user), override_settings(BASE_DIR=Path(tmpdirname)):
                response = self.get(url)

        assert response.status_code == 302


class TestValidateDatesView(TestCase):
    """
    Tests for the validate_dates function-based view.
    """

    def test_valid_dates(self):
        """Should return empty response if dates are valid."""
        user = self.make_user("user")
        today = datetime.date.today()
        data = {
            "start_date": today.isoformat(),
            "end_date": (today + datetime.timedelta(days=1)).isoformat(),
        }
        with self.login(user):
            response = self.client.post(reverse("trips:validate-dates"), data)
        assert response.status_code == 200
        assert response.content == b""

    def test_start_date_before_today(self):
        """Should return error if start_date is before today."""
        user = self.make_user("user")
        today = datetime.date.today()
        data = {
            "start_date": (today - datetime.timedelta(days=1)).isoformat(),
            "end_date": today.isoformat(),
        }
        with self.login(user):
            response = self.client.post(reverse("trips:validate-dates"), data)
        assert b"Start date must be after today" in response.content

    def test_start_date_after_end_date(self):
        """Should return error if start_date is after end_date."""
        user = self.make_user("user")
        today = datetime.date.today()
        data = {
            "start_date": (today + datetime.timedelta(days=2)).isoformat(),
            "end_date": (today + datetime.timedelta(days=1)).isoformat(),
        }
        with self.login(user):
            response = self.client.post(reverse("trips:validate-dates"), data)
        assert b"Start date cannot be after end date" in response.content

    def test_invalid_date_format(self):
        """Should return empty response if date format is invalid."""
        user = self.make_user("user")
        data = {
            "start_date": "not-a-date",
            "end_date": "also-not-a-date",
        }
        with self.login(user):
            response = self.client.post(reverse("trips:validate-dates"), data)
        assert response.status_code == 200
        assert response.content == b""

    def test_both_errors(self):
        """Should return both errors if start_date is before today and after end_date."""
        user = self.make_user("user")
        today = datetime.date.today()
        data = {
            "start_date": (today - datetime.timedelta(days=1)).isoformat(),
            "end_date": (today - datetime.timedelta(days=2)).isoformat(),
        }
        with self.login(user):
            response = self.client.post(reverse("trips:validate-dates"), data)
        assert b"Start date must be after today" in response.content
        assert b"Start date cannot be after end date" in response.content

    def test_missing_start_date(self):
        """Should return empty response if start_date is missing."""
        user = self.make_user("user")
        today = datetime.date.today()
        data = {
            "end_date": (today + datetime.timedelta(days=1)).isoformat(),
        }
        with self.login(user):
            response = self.client.post(reverse("trips:validate-dates"), data)
        assert response.status_code == 200
        assert response.content == b""

    def test_missing_end_date(self):
        """Should return empty response if end_date is missing."""
        user = self.make_user("user")
        today = datetime.date.today()
        data = {
            "start_date": today.isoformat(),
        }
        with self.login(user):
            response = self.client.post(reverse("trips:validate-dates"), data)
        assert response.status_code == 200
        assert response.content == b""

    def test_missing_both_dates(self):
        """Should return empty response if both start_date and end_date are missing."""
        user = self.make_user("user")
        data = {}
        with self.login(user):
            response = self.client.post(reverse("trips:validate-dates"), data)
        assert response.status_code == 200
        assert response.content == b""


class TestGeocodeAddressView(TestCase):
    @patch("trips.views.maps.geocode_location")
    def test_geocode_address_post_found(self, mock_geocode_location):
        from django.urls import reverse

        user = self.make_user("user")
        mock_geocode_location.return_value = [
            {
                "name": "Hotel Roma",
                "address": "Via Roma 1, Rome",
                "lat": 41.9,
                "lon": 12.5,
                "importance": 0.9,
                "place_rank": 30,
            }
        ]
        with self.login(user):
            response = self.client.post(
                reverse("trips:geocode-address"), {"name": "Hotel Roma", "city": "Rome"}
            )
        assert response.status_code == 200
        assert b"Hotel Roma" in response.content
        assert b"Via Roma 1, Rome" in response.content

    @patch("trips.views.maps.geocode_location")
    def test_geocode_address_post_not_found(self, mock_geocode_location):
        from django.urls import reverse

        user = self.make_user("user")
        mock_geocode_location.return_value = []
        with self.login(user):
            response = self.client.post(
                reverse("trips:geocode-address"), {"name": "Hotel Roma", "city": "Rome"}
            )
        assert response.status_code == 200
        assert (
            b"No address found" in response.content or b"found" not in response.content
        )

    def test_geocode_address_post_missing_fields(self):
        from django.urls import reverse

        user = self.make_user("user")
        with self.login(user):
            response = self.client.post(
                reverse("trips:geocode-address"), {"name": "", "city": "Rome"}
            )
        assert response.status_code == 200
        assert (
            b"No address found" in response.content or b"found" not in response.content
        )

    def test_geocode_address_get(self):
        from django.urls import reverse

        user = self.make_user("user")
        with self.login(user):
            response = self.client.get(reverse("trips:geocode-address"))
        assert response.status_code == 200
        assert (
            b"No address found" in response.content or b"found" not in response.content
        )


class TestGeocodeCityView(TestCase):
    @patch("trips.views.maps.geocode_city")
    def test_geocode_city_post_found(self, mock_geocode_city):
        mock_geocode_city.return_value = [
            {
                "name": "Roma",
                "country": "Italia",
                "lat": 41.89,
                "lon": 12.48,
                "importance": 0.9,
            }
        ]
        user = self.make_user("user")
        with self.login(user):
            response = self.client.post(
                reverse("trips:geocode-city"), {"destination": "Roma"}
            )
        assert response.status_code == 200
        assert b"Roma" in response.content

    @patch("trips.views.maps.geocode_city")
    def test_geocode_city_post_not_found(self, mock_geocode_city):
        mock_geocode_city.return_value = []
        user = self.make_user("user")
        with self.login(user):
            response = self.client.post(
                reverse("trips:geocode-city"), {"destination": "XYZ"}
            )
        assert response.status_code == 200

    def test_geocode_city_post_empty(self):
        user = self.make_user("user")
        with self.login(user):
            response = self.client.post(
                reverse("trips:geocode-city"), {"destination": ""}
            )
        assert response.status_code == 200

    def test_geocode_city_get(self):
        user = self.make_user("user")
        with self.login(user):
            response = self.client.get(reverse("trips:geocode-city"))
        assert response.status_code == 200


class TestTransferInfoView(TestCase):
    def test_returns_fragment_with_data(self):
        from datetime import date, timedelta

        from trips.models import Day

        user = self.make_user("user")
        trip = TripFactory(
            author=user,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
        )
        days = list(trip.days.order_by("number"))
        # days[1] is first day of arriving stage — stores transfer_duration_from_prev
        days[1].destination = "OtherCity"
        days[1].save()
        Day.objects.filter(pk=days[1].pk).update(
            transfer_duration_from_prev=90, transfer_distance_from_prev=120
        )

        with self.login(user):
            response = self.client.get(
                reverse("trips:transfer-info", args=[days[1].pk])
            )

        assert response.status_code == 200

    def test_returns_fragment_without_data(self):
        from datetime import date, timedelta

        user = self.make_user("user")
        trip = TripFactory(
            author=user,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
        )
        days = list(trip.days.order_by("number"))

        with self.login(user):
            response = self.client.get(
                reverse("trips:transfer-info", args=[days[0].pk])
            )

        assert response.status_code == 200

    def test_returns_204_when_transfer_info_disabled(self):
        from datetime import date, timedelta

        user = self.make_user("user")
        user.profile.show_transfer_info = False
        user.profile.save()
        trip = TripFactory(
            author=user,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
        )
        day = trip.days.first()

        with self.login(user):
            response = self.client.get(reverse("trips:transfer-info", args=[day.pk]))

        assert response.status_code == 204

    def test_returns_404_for_unauthorized(self):
        from datetime import date, timedelta

        owner = self.make_user("owner")
        other = self.make_user("other")
        trip = TripFactory(
            author=owner,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
        )
        day = trip.days.first()

        with self.login(other):
            response = self.client.get(reverse("trips:transfer-info", args=[day.pk]))

        assert response.status_code == 404


class TestGetTripAddresses(TestCase):
    def test_get_trip_addresses_with_events(self):
        """Test fetching addresses from trip events."""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()
        ExperienceFactory(
            day=day, trip=trip, name="Museum", address="123 Main St", city="Roma"
        )

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "origin"},
            )

        self.response_200(response)
        assertTemplateUsed(response, "trips/includes/trip-address-results.html")
        content = str(response.content)
        assert "Museum" in content
        assert "123 Main St" in content
        assert (
            "Experiences &amp; Restaurants" in content
            or "Experiences & Restaurants" in content
        )

    def test_get_trip_addresses_with_stays(self):
        """Test fetching addresses from trip stays."""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()
        stay = StayFactory(name="Hotel Roma", address="456 Via Roma", city="Roma")
        day.stay = stay
        day.save()

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "destination"},
            )

        self.response_200(response)
        assertTemplateUsed(response, "trips/includes/trip-address-results.html")
        content = str(response.content)
        assert "Hotel Roma" in content
        assert "456 Via Roma" in content
        assert "Hotels &amp; Stays" in content or "Hotels & Stays" in content

    def test_get_trip_addresses_mixed(self):
        """Test fetching addresses from both events and stays."""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()

        # Add an event
        ExperienceFactory(
            day=day, trip=trip, name="Restaurant", address="789 Food St", city="Milano"
        )

        # Add a stay
        stay = StayFactory(name="Hotel Milano", address="101 Sleep Ave", city="Milano")
        day.stay = stay
        day.save()

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "origin"},
            )

        self.response_200(response)
        content = str(response.content)
        # Check both sections are present
        assert "Hotels &amp; Stays" in content or "Hotels & Stays" in content
        assert (
            "Experiences &amp; Restaurants" in content
            or "Experiences & Restaurants" in content
        )
        # Check content
        assert "Restaurant" in content
        assert "789 Food St" in content
        assert "Hotel Milano" in content
        assert "101 Sleep Ave" in content

    def test_get_trip_addresses_no_addresses(self):
        """Test when trip has no addresses."""
        user = self.make_user("user")
        trip = TripFactory(author=user)

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "origin"},
            )

        self.response_200(response)
        # Should return empty content when not found
        content = response.content.decode().strip()
        assert content == "" or "No addresses found" in content

    def test_get_trip_addresses_unauthorized(self):
        """Test unauthorized access to another user's trip."""
        user = self.make_user("user")
        other_user = self.make_user("other_user")
        trip = TripFactory(author=user)

        with self.login(other_user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "origin"},
            )

        self.response_404(response)

    def test_get_trip_addresses_no_trip_id(self):
        """Test when no trip_id is provided."""
        user = self.make_user("user")

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses", data={"field_type": "origin"}
            )

        self.response_200(response)
        # Should return empty content when not found
        content = response.content.decode().strip()
        assert content == "" or "No addresses found" in content

    def test_get_trip_addresses_excludes_empty_addresses(self):
        """Test that events/stays with empty addresses are excluded."""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()

        # Event with address
        ExperienceFactory(
            day=day, trip=trip, name="Museum", address="123 Main St", city="Roma"
        )

        # Event without address
        ExperienceFactory(day=day, trip=trip, name="Park", address="", city="")

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "origin"},
            )

        self.response_200(response)
        content = str(response.content)
        assert "Museum" in content
        assert "Park" not in content

    def test_get_trip_addresses_get_request(self):
        """Test GET request returns empty result."""
        user = self.make_user("user")

        with self.login(user):
            response = self.get("trips:get-trip-addresses")

        self.response_200(response)
        # Should return empty content when not found
        content = response.content.decode().strip()
        assert content == "" or "No addresses found" in content

    def test_get_trip_addresses_all_events_shown(self):
        """Test that all events are shown without pagination."""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()

        # Create 10 events
        for i in range(10):
            ExperienceFactory(
                day=day,
                trip=trip,
                name=f"Event {i}",
                address=f"{i} Street",
                city="Roma",
            )

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "origin"},
            )

        self.response_200(response)
        assertTemplateUsed(response, "trips/includes/trip-address-results.html")
        content = str(response.content)

        # All 10 events should be present
        for i in range(10):
            assert f"Event {i}" in content

        # No "Show more" button should be present
        assert "Show more" not in content

    def test_get_trip_addresses_stays_always_shown_in_full(self):
        """Test that all stays are shown."""
        user = self.make_user("user")
        # Create trip with enough days
        start_date = timezone.now().date()
        end_date = start_date + timezone.timedelta(days=7)
        trip = TripFactory(author=user, start_date=start_date, end_date=end_date)

        # Create 7 unique stays across different days
        days = list(trip.days.all()[:7])
        for i, day in enumerate(days):
            stay = StayFactory(name=f"Hotel {i}", address=f"{i} Hotel St", city="Roma")
            day.stay = stay
            day.save()

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "origin"},
            )

        self.response_200(response)
        content = str(response.content)

        # All stays should be present
        for i in range(len(days)):
            assert f"Hotel {i}" in content

    def test_get_trip_addresses_stays_before_events(self):
        """Test that stays section appears before events section."""
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()

        # Add a stay
        stay = StayFactory(name="Hotel First", address="1 Hotel St", city="Roma")
        day.stay = stay
        day.save()

        # Add an event
        ExperienceFactory(
            day=day, trip=trip, name="Event Second", address="2 Event St", city="Roma"
        )

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "origin"},
            )

        self.response_200(response)
        content = str(response.content)

        # Find positions of stays and events sections
        stays_pos = content.find("Hotels")
        events_pos = content.find("Experiences")

        # Stays section should come before events section
        assert stays_pos < events_pos
        assert events_pos > 0  # Make sure events section was found

    def test_get_trip_addresses_deduplicates_events(self):
        """Test that duplicate events are only shown once."""
        user = self.make_user("user")
        trip = TripFactory(author=user)

        # Create multiple days
        start_date = timezone.now().date()
        end_date = start_date + timezone.timedelta(days=3)
        trip.start_date = start_date
        trip.end_date = end_date
        trip.save()

        days = list(trip.days.all()[:3])

        # Add the same event on multiple days
        for day in days:
            ExperienceFactory(
                day=day,
                trip=trip,
                name="Colosseum Tour",
                address="Piazza del Colosseo",
                city="Roma",
            )

        # Add a different event to ensure there are multiple events
        ExperienceFactory(
            day=days[0],
            trip=trip,
            name="Vatican Museum",
            address="Viale Vaticano",
            city="Roma",
        )

        with self.login(user):
            response = self.post(
                "trips:get-trip-addresses",
                data={"trip_id": trip.pk, "field_type": "origin"},
            )

        self.response_200(response)
        content = str(response.content)

        # Count occurrences of "Colosseum Tour" - should appear only once
        colosseum_count = content.count("Colosseum Tour")
        assert colosseum_count == 1, (
            f"Expected 1 occurrence of 'Colosseum Tour', found {colosseum_count}"
        )

        # Vatican Museum should also appear
        assert "Vatican Museum" in content


class TestTagSuggestionsView(TestCase):
    def test_returns_matching_tags(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()
        ExperienceFactory(day=day, trip=trip, tag="museo")
        ExperienceFactory(day=day, trip=trip, tag="spiaggia")
        with self.login(user):
            response = self.client.get(reverse("trips:tag-suggestions"), {"tag": "mu"})
        assert response.status_code == 200
        assert b"museo" in response.content
        assert b"spiaggia" not in response.content

    def test_returns_all_tags_when_no_query(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()
        ExperienceFactory(day=day, trip=trip, tag="museo")
        ExperienceFactory(day=day, trip=trip, tag="spiaggia")
        with self.login(user):
            response = self.client.get(reverse("trips:tag-suggestions"), {"tag": ""})
        assert response.status_code == 200
        assert b"museo" in response.content
        assert b"spiaggia" in response.content

    def test_excludes_empty_tags(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)
        day = trip.days.first()
        ExperienceFactory(day=day, trip=trip, tag="")
        with self.login(user):
            response = self.client.get(reverse("trips:tag-suggestions"), {"tag": ""})
        assert response.status_code == 200
        assert b"badge" not in response.content

    def test_excludes_other_users_tags(self):
        user = self.make_user("user")
        other = self.make_user("other")
        trip = TripFactory(author=other)
        day = trip.days.first()
        ExperienceFactory(day=day, trip=trip, tag="privato")
        with self.login(user):
            response = self.client.get(reverse("trips:tag-suggestions"), {"tag": ""})
        assert response.status_code == 200
        assert b"privato" not in response.content
