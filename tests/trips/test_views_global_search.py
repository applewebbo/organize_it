import pytest
from pytest_django.asserts import assertTemplateNotUsed, assertTemplateUsed

from tests.test import TestCase
from tests.trips.factories import EventFactory, StayFactory, TripFactory

pytestmark = pytest.mark.django_db


class TestGlobalSearchView(TestCase):
    def test_anonymous_redirects_to_login(self):
        response = self.get("trips:global-search")
        self.response_302(response)

    def test_empty_query_renders_fictional_examples(self):
        user = self.make_user("user")
        TripFactory(author=user, title="Viaggio Reale Segreto")
        with self.login(user):
            response = self.get("trips:global-search")
        self.response_200(response)
        assertTemplateUsed(response, "trips/global-search-page.html")
        assert 'id="gs-examples"' in response.rendered_content
        main_html = response.rendered_content.split('<main class="app-stage">', 1)[1]
        assert "Viaggio Reale Segreto" not in main_html

    def test_short_query_renders_hint_and_no_results(self):
        user = self.make_user("user")
        TripFactory(author=user, title="Roma")
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "R"})
        self.response_200(response)
        assertTemplateUsed(response, "trips/global-search-page.html")
        main_html = response.rendered_content.split('<main class="app-stage">', 1)[1]
        assert "Roma" not in main_html
        assert "Type at least 2 characters to search." in response.rendered_content
        assert "No results found." not in response.rendered_content

    def test_matches_trip_title_and_destination(self):
        user = self.make_user("user")
        TripFactory(author=user, title="Vacanze a Roma", destination="Lazio")
        TripFactory(author=user, title="Weekend a Milano", destination="Lombardia")
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "roma"})
        self.response_200(response)
        main_html = response.rendered_content.split('<main class="app-stage">', 1)[1]
        assert "Vacanze a Roma" in main_html
        assert "Weekend a Milano" not in main_html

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

    def test_results_show_parent_trip_and_dates(self):
        user = self.make_user("user")
        trip = TripFactory(author=user, title="Vacanze a Roma")
        EventFactory(trip=trip, name="Colosseo")
        stay = StayFactory(name="Hotel Colosseo")
        stay.days.create(trip=trip, number=1, date=trip.start_date)
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "colosseo"})
        self.response_200(response)
        assert "Vacanze a Roma" in response.rendered_content

    def test_htmx_request_renders_results_partial(self):
        user = self.make_user("user")
        TripFactory(author=user, title="Vacanze a Roma")
        with self.login(user):
            response = self.client.get(
                self.reverse("trips:global-search"),
                data={"q": "roma"},
                headers={"hx-request": "true"},
            )
        self.response_200(response)
        assertTemplateUsed(response, "trips/global-search-results.html")
        assertTemplateNotUsed(response, "trips/global-search-page.html")

    def test_single_day_stay_does_not_repeat_date(self):
        user = self.make_user("user")
        trip = TripFactory(author=user, title="Vacanze a Roma")
        stay = StayFactory(name="Hotel Singolo")
        day = trip.start_date
        stay.days.create(trip=trip, number=1, date=day)
        with self.login(user):
            response = self.get("trips:global-search", data={"q": "singolo"})
        self.response_200(response)
        assert "Hotel Singolo" in response.rendered_content
        assert " – " not in response.rendered_content
