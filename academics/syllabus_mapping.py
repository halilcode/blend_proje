import re
from decimal import Decimal

from django.core.exceptions import ValidationError

from .models import AssessmentWeight, Offering


MAPPING = re.compile(r"(.+?)\s*->\s*(.+?)\s*=\s*(\d{1,3}(?:\.\d{1,2})?)\s*%")


def apply_syllabus_mappings(offering, data):
    """Apply reviewed assessment-to-LO mappings within the caller's transaction."""
    entries = data["mappings"]
    if not entries:
        raise ValidationError("Review must contain at least one mapping to apply.")
    if data["course_code"] and any(code.strip() != offering.course.code for code in data["course_code"]):
        raise ValidationError("The syllabus course code does not match this offering.")
    Offering.objects.select_for_update().get(pk=offering.pk)
    assessments = dict(offering.assessment_set.values_list("name", "pk"))
    outcomes = dict(offering.learningoutcome_set.values_list("code", "pk"))
    planned = {}
    for entry in entries:
        match = MAPPING.fullmatch(entry.strip())
        if match is None:
            raise ValidationError(f"Invalid mapping: {entry}. Use Assessment -> LO code = 50%.")
        assessment, outcome, percent = match.groups()
        key = (assessments.get(assessment), outcomes.get(outcome))
        weight = Decimal(percent) / Decimal(100)
        if None in key or weight > 1:
            raise ValidationError(f"Mapping requires an existing assessment, learning outcome and valid weight: {entry}.")
        if key in planned:
            raise ValidationError(f"Duplicate mapping: {assessment} -> {outcome}.")
        planned[key] = weight

    created_count = 0
    for (assessment_id, learning_id), weight in planned.items():
        mapping, created = AssessmentWeight.objects.get_or_create(
            assessment_id=assessment_id, learning_id=learning_id, defaults={"weight": weight},
        )
        if mapping.weight != weight:
            raise ValidationError("A reviewed weight conflicts with the live matrix. Compare and edit it in the matrix.")
        created_count += created
    return created_count
