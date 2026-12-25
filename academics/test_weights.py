from decimal import Decimal
from unittest.mock import patch

from django.db import DatabaseError

from academics.models import LearningOutcome, LearningOutcomeMapping, ProgramOutcome
from grading.models import Assessment, AssessmentMapping
from grading.scoring import round_score, student_po_profile

from .test_course_setup import CourseSetupTestCase, User


class WeightTableTests(CourseSetupTestCase):
    """
    CSE 311 example: Midterm → LO1 60, LO2 40; Project → LO1 40, LO2 100;
    LO1 → PO1 100; LO2 → PO1 50, PO2 100.
    """

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.lo2 = LearningOutcome.objects.get(course=cls.cse311.course, number=2)
        cls.project = Assessment.objects.get(offering=cls.cse311, name="Project")
        cls.po1, cls.po2 = ProgramOutcome.objects.filter(department__code="CSE", number__in=(1, 2))

    def cell(self, target, lo):
        kind = "a" if isinstance(target, Assessment) else "p"
        return f"{kind}_{lo.pk}_{target.pk}"

    def table(self):
        """The weights as the page shows them now, as POST data."""
        data = {self.cell(m.assessment, m.learning_outcome): m.weight for m in self.assessment_weights()}
        data |= {self.cell(m.program_outcome, m.learning_outcome): m.weight for m in self.po_weights()}
        return data

    def assessment_weights(self):
        return AssessmentMapping.objects.filter(assessment__offering=self.cse311).order_by("pk")

    def po_weights(self):
        return LearningOutcomeMapping.objects.filter(learning_outcome__course=self.cse311.course).order_by("pk")

    def snapshot(self):
        return list(self.assessment_weights().values()), list(self.po_weights().values())

    def save(self, changes):
        return self.client.post(self.url("weights"), self.table() | changes)

    def test_page_shows_current_weights_and_totals(self):
        response = self.client.get(self.url("weights"))
        form = response.context["form"]
        self.assertEqual(form[self.cell(self.midterm, self.lo1)].value(), 60)
        # The guideline example: LO2's weights add up to 140, and that is allowed.
        self.assertEqual([row["total"] for row in form.assessment_rows()], [100, 140])
        self.assertEqual(form.po_totals()[:3], [150, 100, 0])

    def test_saving_without_changes_changes_nothing(self):
        before = self.snapshot()
        self.assertRedirects(self.save({}), self.url("offering_detail"))
        self.assertEqual(self.snapshot(), before)

    def test_add_change_and_remove_in_one_save(self):
        self.save({
            self.cell(self.midterm, self.lo1): "62,5",  # changed, decimal comma
            self.cell(self.project, self.lo2): "",      # removed
            self.cell(self.po1, self.lo2): "0",         # zero also means "not linked"
            self.cell(self.po2, self.lo1): "25",        # new
        })
        weights = {(m.assessment_id, m.learning_outcome_id): m.weight for m in self.assessment_weights()}
        self.assertEqual(weights, {
            (self.midterm.pk, self.lo1.pk): Decimal("62.5"),
            (self.project.pk, self.lo1.pk): Decimal("40"),
            (self.midterm.pk, self.lo2.pk): Decimal("40"),
        })
        weights = {(m.learning_outcome_id, m.program_outcome_id): m.weight for m in self.po_weights()}
        self.assertEqual(weights, {
            (self.lo1.pk, self.po1.pk): Decimal("100"),
            (self.lo1.pk, self.po2.pk): Decimal("25"),
            (self.lo2.pk, self.po2.pk): Decimal("100"),
        })

    def test_one_invalid_cell_saves_nothing_and_keeps_what_was_typed(self):
        before = self.snapshot()
        for bad in ("101", "-5", "abc"):
            with self.subTest(value=bad):
                response = self.save({
                    self.cell(self.midterm, self.lo1): "10",
                    self.cell(self.po2, self.lo2): bad,
                })
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "LO2 → PO2: 0 ile 100 arasında bir sayı yazın.")
                self.assertContains(response, f'value="{bad}"')
                self.assertEqual(self.snapshot(), before)

    def test_database_error_in_the_middle_rolls_everything_back(self):
        before = self.snapshot()
        with patch.object(LearningOutcomeMapping.objects, "bulk_create", side_effect=DatabaseError):
            with self.assertRaises(DatabaseError):
                self.save({self.cell(self.midterm, self.lo1): "", self.cell(self.po2, self.lo1): "25"})
        self.assertEqual(self.snapshot(), before)

    def test_new_weights_change_the_students_score(self):
        elif_ = User.objects.get(username="elif")
        self.assertEqual(round_score(student_po_profile(elif_)[self.po1.pk]), Decimal("85.0"))
        with patch("academics.views.invalidate_department") as invalidate:
            with self.captureOnCommitCallbacks(execute=True):
                self.save({self.cell(self.po1, self.lo2): ""})
        invalidate.assert_called_once_with(self.cse311.course.department_id)
        # PO1 now comes from LO1 alone.
        self.assertEqual(round_score(student_po_profile(elif_)[self.po1.pk]), Decimal("86.0"))

    def test_other_courses_weights_are_never_shown_or_changed(self):
        self.assertEqual(self.client.get(self.url("weights", self.cse321)).status_code, 404)
        foreign = AssessmentMapping.objects.filter(assessment__offering=self.cse321).first()
        self.save({f"a_{foreign.learning_outcome_id}_{foreign.assessment_id}": "1"})
        old = foreign.weight
        foreign.refresh_from_db()
        self.assertEqual(foreign.weight, old)


class SetupWarningTests(CourseSetupTestCase):
    def warnings(self):
        return self.client.get(self.url("offering_detail")).context["warnings"]

    def test_complete_course_has_no_warnings(self):
        self.assertEqual(self.warnings(), [])

    def test_unlinked_outcome_and_assessment_are_reported(self):
        LearningOutcome.objects.create(course=self.cse311.course, number=3, description="x")
        Assessment.objects.create(offering=self.cse311, name="Quiz 9")
        text = " ".join(self.warnings())
        self.assertIn("LO3 hiçbir değerlendirmeye bağlı değil", text)
        self.assertIn("LO3 hiçbir PO'ya bağlı değil", text)
        self.assertIn("Quiz 9 hiçbir öğrenme çıktısına bağlı değil", text)
        self.assertNotIn("LO1", text)
        self.assertContains(self.client.get(self.url("offering_detail")), "Quiz 9 hiçbir öğrenme")
