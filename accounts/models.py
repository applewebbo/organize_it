from pathlib import Path

import geocoder
from allauth.account.signals import user_signed_up
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.cache import cache
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django_q.tasks import async_task

from .managers import CustomUserManager

PROFILE_CACHE_TIMEOUT = 300  # 5 minutes


class CustomUser(AbstractUser):
    username = None
    email = models.EmailField(_("email address"), unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = CustomUserManager()  # ty: ignore[invalid-assignment]

    def __str__(self):
        return self.email


def get_avatar_choices() -> list[tuple[str, str]]:
    """Discover available avatar PNGs in static/img/avatars without migrations."""
    avatars_dir = Path(settings.BASE_DIR) / "static" / "img" / "avatars"
    if not avatars_dir.is_dir():
        return []
    return [
        (path.name, path.stem.replace("-", " ").replace("_", " ").title())
        for path in sorted(avatars_dir.glob("*.png"))
    ]


class Profile(models.Model):
    """Profile holds user informations not related to auth"""

    CURRENCY_CHOICES = [
        ("EUR", "Euro (€)"),
        ("USD", "US Dollar ($)"),
        ("GBP", "Pound Sterling (£)"),
    ]

    LANGUAGE_CHOICES = [
        ("it", _("Italian")),
        ("en", _("English")),
    ]

    MAP_VIEW_CHOICES = [
        ("list", _("List")),
        ("map", _("Map")),
    ]

    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE)
    fav_trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    # Personal Information (Phase 1)
    first_name = models.CharField(
        _("First name"),
        max_length=150,
        blank=True,
        default="",
    )
    last_name = models.CharField(
        _("Last name"),
        max_length=150,
        blank=True,
        default="",
    )
    avatar = models.CharField(
        _("Avatar"),
        max_length=50,
        blank=True,
        default="",
    )

    # Travel Preferences (Phase 1)
    currency = models.CharField(
        _("Preferred currency"),
        max_length=3,
        choices=CURRENCY_CHOICES,
        default="EUR",
        blank=True,
    )
    default_map_view = models.CharField(
        _("Default map view"),
        max_length=4,
        choices=MAP_VIEW_CHOICES,
        default="list",
    )

    # Home Address (for transfer pre-fill)
    home_address = models.CharField(
        _("Home address"),
        max_length=500,
        blank=True,
        default="",
        help_text=_(
            "Used to pre-fill the origin/destination field in car transfers. "
            "It is not shared or used for any other purpose."
        ),
    )
    home_address_latitude = models.FloatField(null=True, blank=True)
    home_address_longitude = models.FloatField(null=True, blank=True)

    language = models.CharField(
        _("Language"),
        max_length=5,
        choices=LANGUAGE_CHOICES,
        default="it",
    )

    # Display Preferences (Phase 2)
    use_system_theme = models.BooleanField(
        _("Use system theme"),
        default=False,
        help_text=_("Use your device's light/dark system setting."),
    )
    show_transfer_info = models.BooleanField(
        _("Show transfer info"),
        default=True,
        help_text=_("Show duration and distance info between trip stages."),
    )
    show_weather = models.BooleanField(
        _("Show weather forecast"),
        default=True,
        help_text=_("When disabled, weather data is not fetched from the API."),
    )
    notify_daily_digest = models.BooleanField(
        _("Daily digest email"),
        default=True,
        help_text=_("Receive a daily summary email of your trip plan during the trip."),
    )
    ai_suggestions_enabled = models.BooleanField(
        _("Enable AI suggestions"),
        default=False,
        help_text=_(
            "When enabled, the AI suggestions settings and the in-app AI "
            "suggestions features become available."
        ),
    )
    expenses_enabled = models.BooleanField(
        _("Enable expense tracking"),
        default=False,
        help_text=_(
            "When enabled, expense tracking is available in trip details and "
            "mobile navigation."
        ),
    )

    def save(self, *args, **kwargs):
        old = Profile.objects.filter(pk=self.pk).first()
        self._pre_save_instance = old
        # Geocode home_address when set and coordinates are missing
        if self.home_address and not (
            self.home_address_latitude and self.home_address_longitude
        ):
            address_changed = not old or old.home_address != self.home_address
            if address_changed:
                g = geocoder.mapbox(
                    self.home_address, access_token=settings.MAPBOX_ACCESS_TOKEN
                )
                if g.latlng:
                    self.home_address_latitude, self.home_address_longitude = g.latlng
        super().save(*args, **kwargs)
        cache.delete(f"profile_{self.user_id}")

    @property
    def valid_avatar(self) -> str:
        """Return avatar filename if it still exists on disk, else empty string."""
        if not self.avatar:
            return ""
        available = {name for name, _ in get_avatar_choices()}
        return self.avatar if self.avatar in available else ""

    def __str__(self):
        return str(self.user)


class Notification(models.Model):
    """In-app notification sent by an admin to a user."""

    recipient = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    message = models.TextField(_("Message"))
    is_read = models.BooleanField(_("Read"), default=False)
    created_at = models.DateTimeField(_("Created at"), auto_now_add=True)
    created_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_notifications",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Notification")
        verbose_name_plural = _("Notifications")

    def __str__(self):
        return f"{self.recipient} - {self.message[:40]}"


def get_profile(user):
    """Return Profile for user, using cache to avoid repeated DB queries."""
    cache_key = f"profile_{user.pk}"
    profile = cache.get(cache_key)
    if profile is None:
        profile = Profile.objects.select_related("fav_trip").get(user=user)
        cache.set(cache_key, profile, PROFILE_CACHE_TIMEOUT)
    return profile


@receiver(post_save, sender=CustomUser)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.create(user=instance)


@receiver(user_signed_up)
def accept_invitation_on_signup(sender, request, user, **kwargs):
    """Auto-accept a TripInvitation if token was stored in session before signup."""
    from trips.models import TripCollaboration, TripInvitation

    token = request.session.pop("invitation_token", None)
    if not token:
        return

    try:
        invitation = TripInvitation.objects.get(token=token)
    except TripInvitation.DoesNotExist:
        return

    if not invitation.is_valid:
        return

    invitation.is_accepted = True
    invitation.accepted_at = timezone.now()
    invitation.save()

    trip = invitation.trip
    color = TripCollaboration.next_free_color(trip)
    TripCollaboration.objects.get_or_create(
        trip=trip,
        user=user,
        defaults={"color": color, "added_by": invitation.invited_by},
    )


@receiver(post_save, sender=Profile)
def recalculate_home_transfers(sender, instance, **kwargs):
    """When home coords change, recalculate first/last day transfers for active trips."""
    from trips.models import Trip

    old = getattr(instance, "_pre_save_instance", None)
    if old is None and not (
        instance.home_address_latitude and instance.home_address_longitude
    ):
        return
    coords_changed = old is None or (
        old.home_address_latitude != instance.home_address_latitude
        or old.home_address_longitude != instance.home_address_longitude
    )
    if not coords_changed:
        return

    excluded = [Trip.Status.COMPLETED, Trip.Status.ARCHIVED]
    trips = Trip.objects.filter(author=instance.user).exclude(status__in=excluded)
    for trip in trips:
        days = trip.days.order_by("number")
        if not days.exists():
            continue
        first_day = days.first()
        last_day = days.last()
        async_task("trips.tasks.calculate_day_transfer", first_day.pk)
        if last_day.pk != first_day.pk:
            async_task("trips.tasks.calculate_day_transfer", last_day.pk)
