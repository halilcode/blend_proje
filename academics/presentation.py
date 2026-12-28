from django.db.models import Count, Q

from django.utils.translation import gettext as _

from .models import Assessment, ProgramOutcome
from .scoring import profile


def enrolled_course_summaries(student, enrollments):
    enrollments = list(enrollments.prefetch_related("offering__instructors"))
    counts = {
        row["offering_id"]: (row["total"], row["graded"])
        for row in Assessment.objects.filter(
            offering_id__in=[row.offering_id for row in enrollments], published=True,
        ).values("offering_id").annotate(
            total=Count("pk", distinct=True),
            graded=Count("pk", filter=Q(grade__enrollment__student=student), distinct=True),
        )
    }
    outcomes = ProgramOutcome.objects.filter(department_id=student.department_id).in_bulk()
    summaries = []
    for row in enrollments:
        scores = profile(student, offering_ids=[row.offering_id])
        values = [score.value for score in scores.values() if score.value is not None]
        graded_count = counts.get(row.offering_id, (0, 0))
        summaries.append({
            "offering": row.offering,
            "instructors": row.offering.instructors.all(),
            "score": sum(values) / len(values) if values else None,
            "outcomes": [(outcomes[key], score.value) for key, score in scores.items()
                         if key in outcomes and score.value is not None],
            "total": graded_count[0],
            "graded": graded_count[1],
        })
    return summaries


def outcome_flow(outcome, score):
    nodes = [{"id": 0, "column": 2, "label": f"PO {outcome.number} · {outcome.title}",
              "value": score.value, "formula": f"{score.numerator:.4f} ÷ {score.denominator:.4f}"}]
    links = []

    def add_node(column, label, value, formula, target, weight):
        node_id = len(nodes)
        nodes.append({"id": node_id, "column": column, "label": label, "value": value, "formula": formula})
        links.append({"source": node_id, "target": target, "weight": weight, "missing": value is None})
        return node_id

    for course in score.evidence:
        if course.source is None:
            continue
        course_id = add_node(2, course.label, course.value,
                             f"{course.source.numerator:.4f} ÷ {course.source.denominator:.4f}", 0, course.weight)
        assessment_ids = {}
        for learning in course.source.evidence:
            if learning.source is None:
                continue
            learning_id = add_node(1, f"{learning.label} · {course.label}", learning.value,
                                   f"{learning.source.numerator:.4f} ÷ {learning.source.denominator:.4f}",
                                   course_id, learning.weight)
            for assessment in learning.source.evidence:
                if assessment.label in assessment_ids:
                    links.append({"source": assessment_ids[assessment.label], "target": learning_id,
                                  "weight": assessment.weight, "missing": assessment.value is None})
                else:
                    assessment_ids[assessment.label] = add_node(
                        0, assessment.label, assessment.value, _("Points ÷ assessment maximum × 100"),
                        learning_id, assessment.weight,
                    )
    return {"nodes": nodes, "links": links}


