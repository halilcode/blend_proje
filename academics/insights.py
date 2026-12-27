from decimal import Decimal

from django.db.models import Avg, Count

from .models import Grade
from .scoring import profiles


def offering_insights(offering, enrollments, outcomes):
    scores = profiles([row.student for row in enrollments], offering_ids=[offering.pk])
    thresholds = {po.pk: po.threshold for po in outcomes}
    support = []
    for row in enrollments:
        low = sum(score.value is not None and score.value < thresholds[pk]
                  for pk, score in scores[row.student_id].items())
        if low:
            support.append((row.student, low))
    distribution = [0, 0, 0, 0, 0]
    for student_scores in scores.values():
        values = [score.value for score in student_scores.values() if score.value is not None]
        if values:
            average = sum(values) / len(values)
            distribution[min(int(average // 20), 4)] += 1
    return {"support": sorted(support, key=lambda item: -item[1]),
            "distribution": list(zip(("0–19", "20–39", "40–59", "60–79", "80–100"), distribution))}


def peer_comparisons(student, grades):
    grades = list(grades)
    peer_sets = {
        row["assessment_id"]: row for row in Grade.objects.filter(
            assessment_id__in=[grade.assessment_id for grade in grades], assessment__published=True,
        ).exclude(enrollment__student=student).values("assessment_id").annotate(count=Count("pk"), average=Avg("points"))
    }
    return [(grade, peer_sets[grade.assessment_id]["average"] * Decimal(100) / grade.assessment.maximum,
             peer_sets[grade.assessment_id]["count"])
            for grade in grades if peer_sets.get(grade.assessment_id, {}).get("count", 0) >= 10]
