from accounts.models import Profile, get_profile


def user_theme(request):
    """Expose the user's theme preference, avatar, and display name once per request.

    Avoids the repeated ``user.profile`` lookups in the navbar and theme
    templates by reusing ``get_profile`` (which is cached).
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"use_system_theme": False, "user_avatar": "", "user_display_name": ""}
    try:
        profile = get_profile(user)
        full_name = f"{profile.first_name} {profile.last_name}".strip()
        return {
            "use_system_theme": profile.use_system_theme,
            "user_avatar": profile.valid_avatar,
            "user_display_name": full_name or user.email.lower(),
        }
    except Profile.DoesNotExist:
        return {
            "use_system_theme": False,
            "user_avatar": "",
            "user_display_name": user.email.lower(),
        }
