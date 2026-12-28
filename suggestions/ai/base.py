from datetime import date
from typing import Protocol, runtime_checkable

import httpx

from suggestions.schemas import (
    DayItinerary,
    Suggestion,
    SuggestionPrefs,
    TripContext,
    TripItinerary,
    TripStage,
)


class AISuggestionError(Exception):
    """Raised when an AI provider fails to return usable suggestions.

    Mirrors trips.services.GooglePlacesError: callers catch this single type
    regardless of the underlying provider. ``kind`` classifies the failure so
    the UI can show an appropriate message: a configuration problem (missing or
    invalid key), a provider quota/rate limit, the app's own daily generation
    cap, a temporary upstream provider outage, or a generic error.
    """

    CONFIG = "config"
    QUOTA = "quota"
    RATE_LIMIT = "rate_limit"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    GENERIC = "generic"

    def __init__(self, message: str, kind: str = GENERIC):
        super().__init__(message)
        self.kind = kind


def is_upstream_unavailable(exc: Exception, status_code: object = None) -> bool:
    """Return True when exc or status_code indicates a transient upstream outage."""
    if isinstance(exc, (httpx.RequestError, TimeoutError, ConnectionError)):
        return True
    return isinstance(status_code, int) and 500 <= status_code < 600


@runtime_checkable
class TripSuggestionProvider(Protocol):
    """Provider-agnostic contract. Each provider takes the user's API key and
    turns a trip context + preferences into validated suggestions."""

    def generate(
        self, context: TripContext, prefs: SuggestionPrefs
    ) -> list[Suggestion]: ...

    def generate_day(
        self,
        context: TripContext,
        prefs: SuggestionPrefs,
        day_date: date,
        day_stops: list[str] | None = None,
    ) -> DayItinerary: ...

    def generate_trip(
        self,
        context: TripContext,
        prefs: SuggestionPrefs,
        stages: list[TripStage],
    ) -> TripItinerary: ...
