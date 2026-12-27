from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from academics.models import Course, CourseOffering, Department
from accounts.models import User

from .importers import import_csv_grades
from .models import Assessment, Enrollment, Grade
from .services import GradeRow, GradeSaveError, save_grades


class SaveGradesAndCsvImportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        dept = Department.objects.create(code="CSE", name="Bilgisayar Mühendisliği")
        course = Course.objects.create(department=dept, code="CSE 311", name="Software")
        cls.offering = CourseOffering.objects.create(course=course, year=2026, semester="fall")
        cls.instructor = User.objects.create_user("hoca_csv", role=User.Role.INSTRUCTOR, department=dept)
        cls.quiz = Assessment.objects.create(
            offering=cls.offering, name="Quiz 1", kind=Assessment.Kind.QUIZ, max_score=Decimal("20")
        )
        cls.s1 = User.objects.create_user("ogrenci1", role=User.Role.STUDENT, student_number="2021001")
        cls.s2 = User.objects.create_user("ogrenci2", role=User.Role.STUDENT, student_number="2021002")
        cls.outsider = User.objects.create_user("disari", role=User.Role.STUDENT, student_number="2021999")
        cls.e1 = Enrollment.objects.create(student=cls.s1, offering=cls.offering)
        cls.e2 = Enrollment.objects.create(student=cls.s2, offering=cls.offering)

    def test_save_grades_creates_and_updates_in_single_transaction(self):
        rows = [
            GradeRow(row_number=2, student_number="2021001", score=Decimal("18.5")),
            GradeRow(row_number=3, student_number="2021002", score=Decimal("15")),
        ]
        result = save_grades(self.quiz, rows, self.instructor)
        self.assertEqual((result.created, result.updated), (2, 0))
        g1 = Grade.objects.get(enrollment=self.e1, assessment=self.quiz)
        self.assertEqual(g1.score, Decimal("18.50"))
        self.assertEqual(g1.entered_by, self.instructor)

        result2 = save_grades(
            self.quiz, [GradeRow(row_number=2, student_number="2021001", score=Decimal("20"))], self.instructor
        )
        self.assertEqual((result2.created, result2.updated), (0, 1))
        g1.refresh_from_db()
        self.assertEqual(g1.score, Decimal("20.00"))

    def test_save_grades_rejects_score_above_max_and_rolls_back_all(self):
        rows = [
            GradeRow(row_number=2, student_number="2021001", score=Decimal("18")),
            GradeRow(row_number=3, student_number="2021002", score=Decimal("500")),
        ]
        with self.assertRaises(GradeSaveError) as ctx:
            save_grades(self.quiz, rows, self.instructor)

        self.assertEqual(Grade.objects.count(), 0)
        self.assertEqual([e.row_number for e in ctx.exception.errors], [3])

    def test_save_grades_rejects_negative_unknown_and_duplicate_students(self):
        rows = [
            GradeRow(row_number=2, student_number="2021001", score=Decimal("-1")),
            GradeRow(row_number=3, student_number="2021999", score=Decimal("10")),
            GradeRow(row_number=4, student_number="2021002", score=Decimal("12")),
            GradeRow(row_number=5, student_number="2021002", score=Decimal("14")),
        ]
        with self.assertRaises(GradeSaveError) as ctx:
            save_grades(self.quiz, rows, self.instructor)

        self.assertEqual(Grade.objects.count(), 0)
        self.assertEqual([e.row_number for e in ctx.exception.errors], [2, 3, 5])

    def test_save_grades_invalidates_student_cache_on_commit_only(self):
        rows = [GradeRow(row_number=2, student_number="2021001", score=Decimal("17"))]
        with patch("grading.services._invalidate_students") as mock_inv:
            with self.captureOnCommitCallbacks(execute=True):
                save_grades(self.quiz, rows, self.instructor)
        mock_inv.assert_called_once_with([self.s1.id])

        bad_rows = [GradeRow(row_number=2, student_number="2021001", score=Decimal("999"))]
        with patch("grading.services._invalidate_students") as mock_inv:
            with self.captureOnCommitCallbacks(execute=True):
                with self.assertRaises(GradeSaveError):
                    save_grades(self.quiz, bad_rows, self.instructor)
        mock_inv.assert_not_called()

    def test_import_csv_supports_comma_semicolon_decimal_comma_and_bom(self):
        csv_bytes = "\ufeffogrenci_no;not\r\n2021001;17,5\r\n2021002;19,25\r\n".encode("utf-8")
        result = import_csv_grades(self.quiz, csv_bytes, self.instructor)
        self.assertEqual(result.created, 2)
        self.assertEqual(Grade.objects.get(enrollment=self.e1, assessment=self.quiz).score, Decimal("17.50"))
        self.assertEqual(Grade.objects.get(enrollment=self.e2, assessment=self.quiz).score, Decimal("19.25"))

    def test_import_csv_comma_delimiter_without_header(self):
        csv_text = "2021001,14.5\n\n2021002,16\n"
        result = import_csv_grades(self.quiz, csv_text, self.instructor)
        self.assertEqual(result.created, 2)

    def test_import_csv_reports_all_row_errors_and_writes_nothing(self):
        csv_text = "ogrenci_no,not\n2021001,15\n2021002,abc\n2021999,10\n2021001,25\n"
        with self.assertRaises(GradeSaveError) as ctx:
            import_csv_grades(self.quiz, csv_text, self.instructor)

        self.assertEqual(Grade.objects.count(), 0)
        self.assertEqual([e.row_number for e in ctx.exception.errors], [3, 4, 5])

    def test_import_csv_empty_file_raises_error(self):
        with self.assertRaises(GradeSaveError) as ctx:
            import_csv_grades(self.quiz, "ogrenci_no,not\n", self.instructor)
        self.assertEqual(len(ctx.exception.errors), 1)
