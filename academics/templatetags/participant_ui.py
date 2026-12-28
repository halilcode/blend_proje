from django import template

from academics.participants import roster_context

register = template.Library()


@register.inclusion_tag("participant_preview.html", takes_context=True)
def participant_preview(context, offering):
    return roster_context(context["request"].user, offering)

