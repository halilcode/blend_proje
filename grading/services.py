"""The single entry point for writing grades (screens, CSV and Excel all use it)."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Enrollment, Grade


@dataclass(frozen=True)
class GradeRow:
    row_number: int
    student_number: str
    score: Decimal


@dataclass(frozen=True)
class RowError:
    row_number: int
    student_number: str
    message: str


@dataclass(frozen=True)
class SaveResult:
    created: int
    updated: int
    student_ids: list[int]


class GradeSaveError(Exception):
    """Raised when one or more grade rows fail validation; nothing is written."""

    def __init__(self, errors: list[RowError]):
        self.errors = errors
        summary = "; ".join(f"Satır {e.row_number}: {e.message}" for e in errors)
        super().__init__(summary)


def _invalidate_students(student_ids: list[int]) -> None:
    try:
        from .cache import invalidate_students
    except ImportError:
        return
    invalidate_students(student_ids)


def _coerce_row(row, default_row_number: int) -> GradeRow:
    if isinstance(row, GradeRow):
        return row
    return GradeRow(
        row_number=row.get("row_number", default_row_number),
        student_number=str(row.get("student_number", "")),
        score=row.get("score"),
    )


def validate_grade_rows(assessment, rows) -> tuple[list[tuple[Enrollment, Decimal]], list[RowError]]:
    """Validate every row against enrollment membership and Grade model rules."""
    enrollments = {
        e.student.student_number: e
        for e in Enrollment.objects.filter(offering=assessment.offering).select_related("student")
        if e.student.student_number
    }

    valid: list[tuple[Enrollment, Decimal]] = []
    errors: list[RowError] = []
    seen_students: set[str] = set()

    for idx, raw_row in enumerate(rows, start=1):
        row = _coerce_row(raw_row, idx)
        student_no = row.student_number.strip()
        if not student_no:
            errors.append(RowError(row.row_number, "", "Öğrenci numarası boş olamaz."))
            continue

        enrollment = enrollments.get(student_no)
        if enrollment is None:
            errors.append(RowError(row.row_number, student_no, "Öğrenci bu şubeye kayıtlı değil."))
            continue

        if student_no in seen_students:
            errors.append(RowError(row.row_number, student_no, "Aynı öğrenci birden fazla kez geçiyor."))
            continue
        seen_students.add(student_no)

        try:
            score = Decimal(str(row.score))
        except (InvalidOperation, TypeError, ValueError):
            errors.append(RowError(row.row_number, student_no, f"Geçersiz not değeri: '{row.score}'."))
            continue
        if not score.is_finite():
            errors.append(RowError(row.row_number, student_no, "Not geçerli bir sayı olmalıdır."))
            continue

        candidate = Grade(enrollment=enrollment, assessment=assessment, score=score)
        try:
            candidate.clean_fields(exclude=["enrollment", "assessment", "entered_by"])
            candidate.clean()
        except ValidationError as exc:
            msg = "; ".join(exc.messages)
            errors.append(RowError(row.row_number, student_no, msg))
            continue

        valid.append((enrollment, score))

    return valid, errors


def save_grades(assessment, rows, user) -> SaveResult:
    """
    Save many grades of one assessment in a single transaction (#9).

    Contract for every caller: either all rows are saved or none. Every row is
    validated explicitly before writing because bulk_create/bulk_update skip
    Grade.clean() and signals.
    """
    valid_items, errors = validate_grade_rows(assessment, rows)
    if errors:
        raise GradeSaveError(errors)

    enrollment_ids = [enrollment.id for enrollment, _ in valid_items]
    student_ids = [enrollment.student_id for enrollment, _ in valid_items]

    with transaction.atomic():
        existing = {
            g.enrollment_id: g
            for g in Grade.objects.select_for_update().filter(
                assessment=assessment, enrollment_id__in=enrollment_ids
            )
        }
        now = timezone.now()
        to_create: list[Grade] = []
        to_update: list[Grade] = []

        for enrollment, score in valid_items:
            if enrollment.id in existing:
                grade = existing[enrollment.id]
                grade.score = score
                grade.entered_by = user
                grade.updated_at = now
                to_update.append(grade)
            else:
                to_create.append(
                    Grade(enrollment=enrollment, assessment=assessment, score=score, entered_by=user)
                )

        if to_create:
            Grade.objects.bulk_create(to_create)
        if to_update:
            Grade.objects.bulk_update(to_update, ["score", "entered_by", "updated_at"])

        if student_ids:
            transaction.on_commit(lambda: _invalidate_students(student_ids))

    return SaveResult(created=len(to_create), updated=len(to_update), student_ids=student_ids)
