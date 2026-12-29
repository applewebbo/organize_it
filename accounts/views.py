from allauth.account.views import PasswordResetView
from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from trips.models import Trip
from trips.services import GooglePlacesClient, GooglePlacesError

from .forms import ProfileUpdateForm
from .models import Notification, Profile, get_profile


class PrefilledPasswordResetView(PasswordResetView):
    """Password reset that prefills the email from the ``email`` query string."""

    def get_initial(self):
        initial = super().get_initial() or {}
        email = self.request.GET.get("email", "").strip()
        if email:
            initial["email"] = email
        return initial


prefilled_password_reset = PrefilledPasswordResetView.as_view()


def profile(request):
    profile = get_object_or_404(
        Profile.objects.select_related("user"), user=request.user
    )
    form = ProfileUpdateForm(instance=profile)
    context = {
        "user": request.user,
        "profile_form": form,
        "unread_notifications": request.user.notifications.filter(is_read=False),
    }
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.add_message(
                request,
                messages.SUCCESS,
                _("Settings modified succesfully"),
            )
            return redirect(reverse("accounts:profile"))
        context["profile_form"] = form
        return TemplateResponse(request, "account/profile.html", context)

    return TemplateResponse(request, "account/profile.html", context)


@require_POST
def autocomplete_home_address(request):
    """HTMX: search for a home address using Google Places API and return a list of results."""
    query = request.POST.get("home_address", "").strip()
    if query and len(query) >= 3:
        try:
            results = GooglePlacesClient().search_text(query, max_results=5)
            return TemplateResponse(
                request,
                "account/includes/home-address-results.html",
                {"places": results, "found": bool(results)},
            )
        except GooglePlacesError:
            pass
    return TemplateResponse(
        request,
        "account/includes/home-address-results.html",
        {"found": False},
    )


@require_POST
def mark_notification_read(request, pk):
    """HTMX: mark an unread notification belonging to the current user as read."""
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    return HttpResponse(status=204)


@require_POST
def set_focus_trip(request):
    """Set or clear the user's active focus trip from the account popover."""
    profile = get_profile(request.user)
    trip_id = request.POST.get("trip_id", "").strip()
    if trip_id:
        trip = get_object_or_404(
            Trip.objects.filter(
                Q(author=request.user) | Q(collaborators=request.user),
                status__in=(
                    Trip.Status.NOT_STARTED,
                    Trip.Status.IMPENDING,
                    Trip.Status.IN_PROGRESS,
                ),
                wizard_completed=True,
            ).distinct(),
            pk=trip_id,
        )
        profile.fav_trip = trip
    else:
        profile.fav_trip = None
    profile.save(update_fields=["fav_trip"])
    next_url = request.POST.get("next", "").strip()
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = reverse("trips:home")
    return redirect(next_url)


@require_POST
def update_theme(request):
    """Update user theme preference via AJAX (stores in localStorage only if use_system_theme is enabled)"""
    # This endpoint is called when user manually toggles theme in navbar
    # We don't need to save anything server-side since:
    # - If use_system_theme is True, we follow system preference
    # - If use_system_theme is False, theme is stored in localStorage by frontend
    return HttpResponse(status=204)
