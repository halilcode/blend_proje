import re
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .models import AssessmentWeight, Offering


MAPPING = re.compile(r"(.+?)\s*->\s*(.+?)\s*=\s*(\d{1,3}(?:\.\d{1,2})?)\s*%")


def apply_syllabus_mappings(offering, data):
    """Apply reviewed assessment-to-LO mappings within the caller's transaction."""
    entries = data["mappings"]
    if not entries:
        raise ValidationError(_("Review must contain at least one mapping to apply."))
    if data["course_code"] and any(code.strip() != offering.course.code for code in data["course_code"]):
        raise ValidationError(_("The syllabus course code does not match this offering."))
    Offering.objects.select_for_update().get(pk=offering.pk)
    assessments = dict(offering.assessment_set.values_list("name", "pk"))
    outcomes = dict(offering.learningoutcome_set.values_list("code", "pk"))
    planned = {}
    for entry in entries:
        match = MAPPING.fullmatch(entry.strip())
        if match is None:
            raise ValidationError(_("Invalid mapping: %(entry)s. Use Assessment -> LO code = 50%%.") % {"entry": entry})
        assessment, outcome, percent = match.groups()
        key = (assessments.get(assessment), outcomes.get(outcome))
        weight = Decimal(percent) / Decimal(100)
        if None in key or weight > 1:
            raise ValidationError(_("Mapping requires an existing assessment, learning outcome and valid weight: %(entry)s.") % {"entry": entry})
        if key in planned:
            raise ValidationError(_("Duplicate mapping: %(entry)s.") % {"entry": f"{assessment} -> {outcome}"})
        planned[key] = weight

    created_count = 0
    for (assessment_id, learning_id), weight in planned.items():
        mapping, created = AssessmentWeight.objects.get_or_create(
            assessment_id=assessment_id, learning_id=learning_id, defaults={"weight": weight},
        )
        if mapping.weight != weight:
            raise ValidationError(_("A reviewed weight conflicts with the live matrix. Compare and edit it in the matrix."))
        created_count += created
    return created_count
