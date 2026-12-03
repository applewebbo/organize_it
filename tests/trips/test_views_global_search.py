import pytest
from pytest_django.asserts import assertTemplateUsed

from tests.test import TestCase
from tests.trips.factories import EventFactory, StayFactory, TripFactory

pytestmark = pytest.mark.django_db


class TestGlobalSearchView(TestCase):
    def test_anonymous_redirects_to_login(self):
        response = self.get("trips:global-search")
        self.response_302(response)

    def test_short_query_renders_no_results(self):
        user = self.make_user("user")
        TripFactory(author=user, title="Roma")
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "R"})
        self.response_200(response)
        assertTemplateUsed(response, "trips/global-search-page.html")
        assert "Roma" not in response.rendered_content

    def test_missing_query_renders_page(self):
        user = self.make_user("user")
        with self.login(user):
            response = self.get("trips:global-search")
        self.response_200(response)
        assertTemplateUsed(response, "trips/global-search-page.html")

    def test_matches_trip_title_and_destination(self):
        user = self.make_user("user")
        TripFactory(author=user, title="Vacanze a Roma", destination="Lazio")
        other = TripFactory(
            author=user, title="Weekend a Milano", destination="Lombardia"
        )
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "roma"})
        self.response_200(response)
        assert "Vacanze a Roma" in response.rendered_content
        assert "Weekend a Milano" not in response.rendered_content
        assert other not in response.context["trip_matches"]

    def test_matches_event_name(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)
        event = EventFactory(trip=trip, name="Colosseo guided tour")
        EventFactory(trip=TripFactory(author=user), name="Museum visit")
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "colosseo"})
        self.response_200(response)
        assert event in response.context["event_matches"]
        assert response.context["has_results"]

    def test_matches_stay_name(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)
        stay = StayFactory(name="Grand Hotel Pluto")
        stay.days.create(trip=trip, number=1, date=trip.start_date)
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "pluto"})
        self.response_200(response)
        assert stay in response.context["stay_matches"]

    def test_excludes_other_users_trips(self):
        owner = self.make_user("owner")
        other = self.make_user("other")
        TripFactory(author=owner, title="Segreto")
        with self.login(other):
            response = self.get("trips:global-search", data={"q": "segreto"})
        self.response_200(response)
        assert not response.context["has_results"]

    def test_includes_collaborated_trips(self):
        author = self.make_user("author")
        collaborator = self.make_user("collab")
        trip = TripFactory(author=author, title="Viaggio condiviso")
        trip.collaborations.create(user=collaborator, color="blue", added_by=author)
        with self.login(collaborator):
            response = self.get("trips:global-search", data={"q": "condiviso"})
        self.response_200(response)
        assert response.context["has_results"]

    def test_excludes_wizard_drafts(self):
        user = self.make_user("user")
        TripFactory(author=user, title="Bozza", wizard_completed=False)
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "bozza"})
        self.response_200(response)
        assert not response.context["has_results"]

    def test_no_results(self):
        user = self.make_user("user")
        TripFactory(author=user, title="Roma")
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "zanzibar"})
        self.response_200(response)
        assert not response.context["has_results"]
        assert "No results found." in response.rendered_content

    def test_htmx_renders_partial(self):
        user = self.make_user("user")
        TripFactory(author=user, title="Roma")
        with self.login(user):
            response = self.get(
                "trips:global-search",
                data={"q": "roma"},
                extra={"HTTP_HX_REQUEST": "true"},
            )
        self.response_200(response)
        assertTemplateUsed(response, "trips/global-search-results.html")

    def test_dropdown_limits_to_five_with_view_all(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)
        for i in range(6):
            EventFactory(trip=trip, name=f"Museo {i}")
        with self.login(user):
            response = self.get(
                "trips:global-search",
                data={"q": "museo"},
                extra={"HTTP_HX_REQUEST": "true"},
            )
        self.response_200(response)
        content = response.rendered_content
        assert content.count("Museo") == 5
        assert "View all results" in content

    def test_page_shows_parent_trip_details(self):
        user = self.make_user("user")
        trip = TripFactory(author=user, title="Vacanze a Roma")
        EventFactory(trip=trip, name="Colosseo")
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "colosseo"})
        self.response_200(response)
        assert "Vacanze a Roma" in response.rendered_content

    def test_dropdown_hides_parent_trip_details(self):
        user = self.make_user("user")
        trip = TripFactory(author=user, title="Vacanze a Roma")
        EventFactory(trip=trip, name="Colosseo")
        with self.login(user):
            response = self.get(
                "trips:global-search",
                data={"q": "colosseo"},
                extra={"HTTP_HX_REQUEST": "true"},
            )
        self.response_200(response)
        assert "Colosseo" in response.rendered_content
        assert "Vacanze a Roma" not in response.rendered_content
