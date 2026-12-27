from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from .models import AssessmentWeight, CourseWeight, Enrollment, Grade, OutcomeWeight

ZERO = Decimal(0)


@dataclass(frozen=True)
class Evidence:
    label: str
    value: Decimal | None
    weight: Decimal
    source: "Score | None" = None


@dataclass(frozen=True)
class Score:
    value: Decimal | None
    numerator: Decimal
    denominator: Decimal
    possible: Decimal
    coverage: Decimal
    evidence: tuple[Evidence, ...]

    @property
    def provisional(self):
        return self.value is not None and self.coverage < 1


def weighted(evidence):
    evidence = tuple(evidence)
    if any(not item.weight.is_finite() or item.weight < ZERO for item in evidence):
        raise ValueError("Weights must be finite and nonnegative.")
    observed = [item for item in evidence if item.value is not None and item.weight > ZERO]
    possible = sum((item.weight for item in evidence), ZERO)
    denominator = sum((item.weight for item in observed), ZERO)
    numerator = sum((item.value * item.weight for item in observed), ZERO)
    covered = sum((item.weight * (item.source.coverage if item.source else 1) for item in observed), ZERO)
    return Score(numerator / denominator if denominator else None, numerator, denominator,
                 possible, covered / possible if possible else ZERO, evidence)


def learning_scores(enrollment, grade_values, assessment_links, overrides):
    lo_evidence = defaultdict(list)
    for link in assessment_links:
        assessment = link.assessment
        points = overrides.get(assessment.pk, grade_values.get((enrollment.pk, assessment.pk)))
        normalized = points * 100 / assessment.maximum if points is not None else None
        label = f"{assessment.name} ({points} / {assessment.maximum})" if points is not None else assessment.name
        lo_evidence[link.learning_id].append(Evidence(label, normalized, link.weight))

    return {key: weighted(evidence) for key, evidence in lo_evidence.items()}


def course_scores(enrollment, grade_values, assessment_links, outcome_links, overrides):
    learning_results = learning_scores(enrollment, grade_values, assessment_links, overrides)
    po_evidence = defaultdict(list)
    for link in outcome_links:
        score = learning_results.get(link.learning_id, weighted(()))
        po_evidence[link.outcome_id].append(Evidence(link.learning.code, score.value, link.weight, score))
    return {key: weighted(evidence) for key, evidence in po_evidence.items()}


def profiles(students, term_id=None, overrides=None, offering_ids=None):
    students = list(students)
    enrollments = Enrollment.objects.filter(student__in=students).select_related("offering__course", "offering__term")
    if term_id:
        enrollments = enrollments.filter(offering__term_id=term_id)
    if offering_ids is not None:
        enrollments = enrollments.filter(offering_id__in=offering_ids)
    enrollments = list(enrollments.order_by("-offering__term__starts_on", "-pk"))
    if settings.RETAKE_POLICY == "latest":
        latest = {}
        for enrollment in enrollments:
            latest.setdefault((enrollment.student_id, enrollment.offering.course_id), enrollment)
        enrollments = list(latest.values())

    ids = {enrollment.offering_id for enrollment in enrollments}
    grades = {(grade.enrollment_id, grade.assessment_id): grade.points for grade in Grade.objects.filter(
        enrollment_id__in=[enrollment.pk for enrollment in enrollments], assessment__published=True
    )}
    assessment_links, outcome_links, course_weights = defaultdict(list), defaultdict(list), defaultdict(list)
    for link in AssessmentWeight.objects.filter(learning__offering_id__in=ids).select_related("assessment", "learning"):
        assessment_links[link.learning.offering_id].append(link)
    for link in OutcomeWeight.objects.filter(learning__offering_id__in=ids).select_related("learning"):
        outcome_links[link.learning.offering_id].append(link)
    for link in CourseWeight.objects.filter(offering_id__in=ids):
        course_weights[link.offering_id].append(link)

    evidence = {student.pk: defaultdict(list) for student in students}
    for enrollment in enrollments:
        offering = enrollment.offering
        scores = course_scores(enrollment, grades, assessment_links[offering.pk], outcome_links[offering.pk],
                               (overrides or {}).get(enrollment.student_id, {}))
        for link in course_weights[offering.pk]:
            score = scores.get(link.outcome_id, weighted(()))
            evidence[enrollment.student_id][link.outcome_id].append(
                Evidence(str(offering), score.value, Decimal(link.weight), score)
            )
    return {student: {po: weighted(items) for po, items in scores.items()} for student, scores in evidence.items()}


def profile(student, term_id=None, overrides=None, offering_ids=None):
    return profiles([student], term_id, {student.pk: overrides or {}}, offering_ids)[student.pk]

