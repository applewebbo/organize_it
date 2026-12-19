from django import forms
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe


class AvatarRadioSelect(forms.RadioSelect):
    """Custom widget to display avatar choices as radio buttons with images"""

    def render(self, name, value, attrs=None, renderer=None):
        attrs = self.build_attrs(attrs or {}, {"name": name})
        output = ['<div class="p2-avatar-grid">']

        for i, (option_value, option_label) in enumerate(self.choices):
            if option_value:  # Skip empty choice
                option_id = f"{attrs.get('id', 'id_avatar')}_{i}"
                image_url = static(f"img/avatars/{option_value}")
                # Safe: only generating checked attribute string, no user input
                checked_attr = mark_safe(  # nosec B703 B308
                    'checked="checked"' if option_value == value else ""
                )

                output.append(
                    format_html(
                        '<label for="{}" class="p2-avatar-choice" title="{}">'
                        '<input type="radio" name="{}" value="{}" id="{}" {}>'
                        '<img src="{}" alt="{}">'
                        "</label>",
                        option_id,
                        option_label,
                        name,
                        option_value,
                        option_id,
                        checked_attr,
                        image_url,
                        option_label,
                    )
                )

        output.append("</div>")
        # Safe: all HTML generated via format_html which escapes user input
        return mark_safe("\n".join(output))  # nosec B703 B308
