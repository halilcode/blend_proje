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
    items = []
    for item in menu_for(request.user):
        url = reverse(item.url_name)
        items.append({
            "label": item.label,
            "description": item.description,
            "url": url,
            "current": request.path == url,
        })
    return items
