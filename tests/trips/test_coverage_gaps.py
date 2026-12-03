"""Coverage gap tests for views and app config introduced without tests on
this branch (stays_section from the stay pre-fill feature, main-transfer
detail/delete modal, TripsAppConfig.ready macOS dev patch)."""

import sys
from unittest.mock import patch

import pytest
from pytest_django.asserts import assertTemplateUsed

from tests.test import TestCase
from tests.trips.factories import MainTransferFactory, TripFactory
from trips.apps import TripsConfig

pytestmark = pytest.mark.django_db


class TestStaysSection(TestCase):
    def test_get(self):
        user = self.make_user("user")
        trip = TripFactory(author=user)
        with self.login(user):
            response = self.get("trips:stays-section", trip_id=trip.pk)
        self.response_200(response)
        assertTemplateUsed(response, "trips/includes/stays-section.html")
        assert response.context["trip"] == trip


class TestMainTransferDetailAndDelete(TestCase):
    def test_detail(self):
        user = self.make_user("user")
        transfer = MainTransferFactory(trip=TripFactory(author=user))
        with self.login(user):
            response = self.get("trips:main-transfer-detail", pk=transfer.pk)
        self.response_200(response)
        assertTemplateUsed(response, "trips/main-transfer-detail.html")
        assert response.context["transfer"] == transfer

    def test_delete_get_renders_confirm(self):
        user = self.make_user("user")
        transfer = MainTransferFactory(trip=TripFactory(author=user))
        with self.login(user):
            response = self.get("trips:delete-main-transfer", pk=transfer.pk)
        self.response_200(response)
        assertTemplateUsed(response, "trips/main-transfer-delete.html")


class TestTripsAppReady(TestCase):
    def test_ready_patches_mp_context_on_macos_dev(self):
        config = TripsConfig("trips", __import__("trips"))
        with (
            patch.object(sys, "platform", "darwin"),
            patch("trips.apps.settings") as mock_settings,
            patch("trips.apps.TripsConfig._patch_qcluster_mp_context") as mock_patch,
        ):
            mock_settings.ENVIRONMENT = "dev"
            config.ready()
        mock_patch.assert_called_once()

    def test_patch_qcluster_mp_context_removes_fork(self):
        import multiprocessing

        TripsConfig._patch_qcluster_mp_context()
        try:
            assert "fork" not in multiprocessing.get_all_start_methods()
        finally:
            # Reload the module to restore the original function.
            import importlib

            importlib.reload(multiprocessing)
