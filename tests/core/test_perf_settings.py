import pytest
from django.conf import settings
from django.template import engines
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_template_debug_follows_settings_debug():
    assert settings.DEBUG is False
    assert "debug" not in settings.TEMPLATES[0]["OPTIONS"]
    assert engines["django"].engine.debug is False


def test_browser_reload_excluded_outside_dev():
    assert "django_browser_reload" not in settings.INSTALLED_APPS
    assert (
        "django_browser_reload.middleware.BrowserReloadMiddleware"
        not in settings.MIDDLEWARE
    )


def test_trip_list_omits_map_and_sortable_assets(client, user_factory):
    user = user_factory()
    client.force_login(user)
    res = client.get(reverse("trips:trip-list"))
    assert res.status_code == 200
    html = res.content.decode()
    assert "leaflet.css" not in html
    assert "sortable.js" not in html
    assert "embed-map.js" not in html


def test_unauth_home_omits_map_and_sortable_assets(client):
    res = client.get(reverse("trips:home"))
    assert res.status_code == 200
    html = res.content.decode()
    assert "leaflet.css" not in html
    assert "sortable.js" not in html
    assert "embed-map.js" not in html


def test_auth_home_omits_map_and_sortable_assets(client, user_factory):
    user = user_factory()
    client.force_login(user)
    res = client.get(reverse("trips:home"))
    assert res.status_code == 200
    html = res.content.decode()
    assert "leaflet.css" not in html
    assert "sortable.js" not in html
    assert "embed-map.js" not in html


def test_trip_detail_includes_map_and_sortable_assets(
    client, user_factory, trip_factory
):
    user = user_factory()
    trip = trip_factory(author=user)
    client.force_login(user)
    res = client.get(reverse("trips:trip-detail", args=[trip.pk]))
    assert res.status_code == 200
    html = res.content.decode()
    assert "leaflet.css" in html
    assert "sortable.js" in html
    assert "embed-map.js" in html


def test_trip_map_includes_leaflet_without_sortable_or_embed_map(
    client, user_factory, trip_factory
):
    user = user_factory()
    trip = trip_factory(author=user)
    client.force_login(user)
    res = client.get(reverse("trips:trip-map", args=[trip.pk]))
    assert res.status_code == 200
    html = res.content.decode()
    assert "leaflet.css" in html
    assert "trip-map.js" in html
    assert "sortable.js" not in html
    assert "embed-map.js" not in html
