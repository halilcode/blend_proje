from django import template
from django.urls import reverse

from accounts.navigation import menu_for

register = template.Library()


@register.simple_tag(takes_context=True)
def role_menu(context):
    """Menu items for the current user: label, description, url, and whether the page is open now."""
    request = context.get("request")
    if request is None or not hasattr(request, "user"):
        return []
    items = [
        {"label": item.label, "description": item.description, "url": reverse(item.url_name)}
        for item in menu_for(request.user)
    ]
    # Inner pages (/dersler/3/) mark their menu item too; the longest match wins,
    # so /raporlar/katki-matrisi/ does not mark /raporlar/ as well.
    matches = [item["url"] for item in items if request.path.startswith(item["url"])]
    current = max(matches, key=len, default=None)
    for item in items:
        item["current"] = item["url"] == current
    return items
