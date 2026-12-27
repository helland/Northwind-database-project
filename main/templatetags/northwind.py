"""Template tags that write amounts, dates and statuses the same way on every page."""

from django import template
from django.utils.html import format_html
from django.utils.safestring import SafeString

from .. import formats

register = template.Library()

register.filter("money", formats.money)
register.filter("day", formats.day, expects_localtime=True)


@register.filter
def badge(status: formats.Status) -> SafeString:
    """The status as a coloured label."""
    colour = formats.STATUS_COLOURS[status]
    return format_html('<span class="badge text-bg-{}">{}</span>', colour, status.label)
