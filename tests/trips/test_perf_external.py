from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from suggestions.models import AICredentials, SuggestionPreferences
from suggestions.services import _cache_key, generate_suggestions, merge_preferences
from trips.utils.geocoding import geocode_city
from trips.utils.images import search_unsplash_photos, search_wikimedia_photos
from trips.weather import fetch_weather_for_trip

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def test_unsplash_caches_empty_list(settings):
    settings.UNSPLASH_ACCESS_KEY = "test-key"
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"results": []}
    mock_resp.raise_for_status.return_value = None

    with patch("trips.utils.images.requests.get", return_value=mock_resp) as mock_get:
        first = search_unsplash_photos("nonexistentplace123")
        second = search_unsplash_photos("nonexistentplace123")

    assert first == []
    assert second == []
    assert mock_get.call_count == 1


def test_wikimedia_caches_empty_list():
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"query": {"pages": {}}}
    mock_resp.raise_for_status.return_value = None

    with patch("trips.utils.images.requests.get", return_value=mock_resp) as mock_get:
        first = search_wikimedia_photos("nonexistentplace123")
        second = search_wikimedia_photos("nonexistentplace123")

    assert first == []
    assert second == []
    assert mock_get.call_count == 1


def test_geocode_city_uses_safe_hashed_cache_key():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = []

    with (
        patch("trips.utils.geocoding.rate_limit_check"),
        patch("trips.utils.geocoding.requests.get", return_value=mock_resp) as mock_get,
    ):
        first = geocode_city("New York City")
        second = geocode_city("New York City")

    assert first == []
    assert second == []
    assert mock_get.call_count == 1


def test_generate_suggestions_cache_hit_skips_context_queries(
    user_factory, trip_factory, settings
):
    settings.FIELD_ENCRYPTION_KEY = "X96Gmf2WBHNi4IfGu474va9oI32nCcRONTmK9hLuoSc="
    user = user_factory()
    trip = trip_factory(author=user)
    AICredentials.objects.create(
        user=user, provider="gemini", api_key_encrypted="dummy-key"
    )
    prefs = merge_preferences(SuggestionPreferences.objects.filter(user=user).first())
    key = _cache_key(trip, prefs, "en", None)
    cached_payload = [
        {
            "name": "Colosseum",
            "kind": "experience",
            "address": "Piazza del Colosseo",
            "description": "Ancient amphitheatre",
        }
    ]
    cache.set(key, cached_payload, 3600)

    with CaptureQueriesContext(connection) as ctx:
        result = generate_suggestions(user, trip, language="en")

    assert len(result) == 1
    assert not any('FROM "trips_event"' in q["sql"] for q in ctx)


def test_fetch_weather_for_trip_prefetches_and_bulk_updates(
    httpx_mock, user_factory, trip_factory, stay_factory, open_meteo_response
):
    user = user_factory()
    start = date.today()
    trip = trip_factory(
        author=user, start_date=start, end_date=start + timedelta(days=3)
    )
    stay = stay_factory(author=user, latitude=41.9, longitude=12.5)
    trip.days.update(stay=stay)
    httpx_mock.add_response(json=open_meteo_response)

    with CaptureQueriesContext(connection) as ctx:
        fetch_weather_for_trip(trip)

    # 1 HTTP call for shared (41.9, 12.5) stay across all 4 days
    assert len(httpx_mock.get_requests()) == 1
    # Single bulk UPDATE instead of 4 individual Day.save() updates
    day_updates = [q["sql"] for q in ctx if q["sql"].startswith('UPDATE "trips_day"')]
    assert len(day_updates) == 1


def test_fetch_weather_for_trip_handles_missing_coords_and_errors(
    httpx_mock, user_factory, trip_factory, stay_factory, open_meteo_response
):
    user = user_factory()
    start = date.today()
    trip = trip_factory(
        author=user, start_date=start, end_date=start + timedelta(days=1)
    )
    # Day 1 has no coords; Day 2 has stay coords and hits network error
    stay = stay_factory(author=user, latitude=41.9, longitude=12.5)
    day2 = trip.days.order_by("number").last()
    day2.stay = stay
    day2.save(update_fields=["stay"])
    httpx_mock.add_exception(Exception("Network error"))

    fetch_weather_for_trip(trip)
    day2.refresh_from_db()
    assert day2.weather_data is None


def test_fetch_weather_for_trip_skips_when_date_missing_in_response(
    httpx_mock, user_factory, trip_factory, stay_factory, open_meteo_response
):
    user = user_factory()
    start = date.today()
    trip = trip_factory(author=user, start_date=start, end_date=start)
    stay = stay_factory(author=user, latitude=41.9, longitude=12.5)
    trip.days.update(stay=stay)
    empty_response = {
        **open_meteo_response,
        "daily": {**open_meteo_response["daily"], "time": []},
    }
    httpx_mock.add_response(json=empty_response)

    fetch_weather_for_trip(trip)
    day = trip.days.first()
    assert day.weather_data is None
