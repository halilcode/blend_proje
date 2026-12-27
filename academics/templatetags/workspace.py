from django import template
from django.urls import reverse

from academics.workspace import workspace_data

register = template.Library()


@register.inclusion_tag("workspace_hero.html", takes_context=True)
def workspace_hero(context):
    data = workspace_data(context)
    data["dashboard_url"] = reverse(
        "analytics" if context["request"].user.role == "head" else "dashboard",
    )
    return data

