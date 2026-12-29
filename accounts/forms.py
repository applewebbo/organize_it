from typing import cast

from allauth.account.forms import LoginForm
from django import forms
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from trips.models import Trip

from .models import CustomUser, Profile, get_avatar_choices
from .widgets import AvatarRadioSelect


class AdminNotificationForm(forms.Form):
    """Admin form to send an in-app notification to selected users."""

    message = forms.CharField(
        label=_("Message"),
        widget=forms.Textarea(attrs={"rows": 4}),
    )


class AdminEmailForm(forms.Form):
    """Admin form to send an email to selected users."""

    subject = forms.CharField(label=_("Subject"), max_length=200)
    body = forms.CharField(
        label=_("Body"),
        widget=forms.Textarea(attrs={"rows": 6}),
    )


class CustomLoginForm(LoginForm):
    """Login form that drops allauth's password reset help_text.

    The login template renders its own styled Forgot Password link, so the
    default help_text link would show up as a duplicate.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].help_text = ""


class CustomUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ("email",)


class CustomUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = CustomUser
        fields = ("email",)  # ty: ignore[invalid-assignment]


class ProfileUpdateForm(forms.ModelForm):
    """Form for Profile that allows the user to update personal information and preferences"""

    avatar = forms.ChoiceField(
        required=False,
        label=_("Avatar"),
        widget=AvatarRadioSelect(),
    )

    class Meta:
        model = Profile
        fields = (
            "first_name",
            "last_name",
            "home_address",
            "home_address_latitude",
            "home_address_longitude",
            "avatar",
            "currency",
            "language",
            "default_map_view",
            "use_system_theme",
            "show_transfer_info",
            "show_weather",
            "notify_daily_digest",
            "expenses_enabled",
            "fav_trip",
        )
        labels = {
            "first_name": _("First name"),
            "last_name": _("Last name"),
            "home_address": _("Home address"),
            "avatar": _("Avatar"),
            "currency": _("Preferred currency"),
            "language": _("Email language"),
            "default_map_view": _("Default event view"),
            "use_system_theme": _("Use your device's light/dark system setting."),
            "show_transfer_info": _("Show transfer info"),
            "show_weather": _("Show weather forecast"),
            "notify_daily_digest": _("Daily digest email"),
            "expenses_enabled": _("Enable expense tracking"),
            "fav_trip": _("Focus trip"),
        }
        widgets = {
            "first_name": forms.TextInput(
                attrs={"class": "input input-bordered w-full"}
            ),
            "last_name": forms.TextInput(
                attrs={"class": "input input-bordered w-full"}
            ),
            "home_address": forms.TextInput(
                attrs={
                    "class": "input input-bordered w-full",
                    "placeholder": _("Full address (street, city, country)"),
                }
            ),
            "avatar": AvatarRadioSelect(),
            "currency": forms.Select(attrs={"class": "select select-bordered w-full"}),
            "default_map_view": forms.Select(
                attrs={"class": "select select-bordered w-full"}
            ),
            "language": forms.Select(attrs={"class": "select select-bordered w-full"}),
            "use_system_theme": forms.CheckboxInput(
                attrs={"class": "checkbox checkbox-sm"}
            ),
            "show_transfer_info": forms.CheckboxInput(
                attrs={"class": "checkbox checkbox-sm"}
            ),
            "show_weather": forms.CheckboxInput(
                attrs={"class": "checkbox checkbox-sm"}
            ),
            "notify_daily_digest": forms.CheckboxInput(
                attrs={"class": "checkbox checkbox-sm"}
            ),
            "expenses_enabled": forms.CheckboxInput(
                attrs={"class": "checkbox checkbox-sm"}
            ),
            "fav_trip": forms.Select(attrs={"class": "select select-bordered w-full"}),
            "home_address_latitude": forms.HiddenInput(),
            "home_address_longitude": forms.HiddenInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        avatar_field = cast(forms.ChoiceField, self.fields["avatar"])
        avatar_field.choices = get_avatar_choices()
        fav_trip_field = cast(forms.ModelChoiceField, self.fields["fav_trip"])
        fav_trip_field.empty_label = _("- Select an option -")
        if self.instance and self.instance.user_id:
            fav_trip_field.queryset = (
                Trip.objects.filter(
                    Q(author=self.instance.user) | Q(collaborators=self.instance.user),
                    status__in=(
                        Trip.Status.NOT_STARTED,
                        Trip.Status.IMPENDING,
                        Trip.Status.IN_PROGRESS,
                    ),
                    wizard_completed=True,
                )
                .order_by("start_date", "pk")
                .distinct()
            )
        else:
            fav_trip_field.queryset = Trip.objects.none()
        self.fields["default_map_view"].empty_label = None
