from decimal import Decimal
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from academics.models import CourseOffering, LearningOutcome
from grading.models import Assessment, Grade


class CourseSetupTestCase(TestCase):
    """`hoca` teaches CSE 311 and MAT 241; CSE 321 belongs to `hoca2`."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.cse311 = CourseOffering.objects.get(course__code="CSE 311")
        cls.cse321 = CourseOffering.objects.get(course__code="CSE 321")
        cls.lo1 = LearningOutcome.objects.get(course=cls.cse311.course, number=1)
        cls.midterm = Assessment.objects.get(offering=cls.cse311, name="Midterm")

    def setUp(self):
        self.login("hoca")

    def login(self, username):
        self.client.force_login(User.objects.get(username=username))

    def url(self, name, offering=None, **kwargs):
        return reverse(f"academics:{name}", kwargs={"offering_id": (offering or self.cse311).pk, **kwargs})


class CourseAccessTests(CourseSetupTestCase):
    def test_instructor_sees_only_own_courses(self):
        response = self.client.get(reverse("academics:course_list"))
        self.assertContains(response, "CSE 311")
        self.assertContains(response, "MAT 241")
        self.assertNotContains(response, "CSE 321")

    def test_another_instructors_course_is_not_found(self):
        other_lo = self.cse321.course.learning_outcomes.first()
        other_assessment = self.cse321.assessments.first()
        urls = [
            self.url("offering_detail", self.cse321),
            self.url("lo_add", self.cse321),
            self.url("lo_edit", self.cse321, pk=other_lo.pk),
            self.url("lo_delete", self.cse321, pk=other_lo.pk),
            self.url("assessment_add", self.cse321),
            self.url("assessment_edit", self.cse321, pk=other_assessment.pk),
            self.url("assessment_delete", self.cse321, pk=other_assessment.pk),
            # own course in the address, someone else's object behind it
            self.url("lo_edit", pk=other_lo.pk),
            self.url("lo_delete", pk=other_lo.pk),
            self.url("assessment_edit", pk=other_assessment.pk),
            self.url("assessment_delete", pk=other_assessment.pk),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, {}).status_code, 404)

    def test_admin_can_open_any_course_but_department_head_cannot(self):
        self.login("admin")
        self.assertEqual(self.client.get(self.url("offering_detail")).status_code, 200)
        self.login("bolum_baskani")
        self.assertEqual(self.client.get(self.url("offering_detail")).status_code, 403)

    def test_course_page_lists_outcomes_and_assessments(self):
        response = self.client.get(self.url("offering_detail"))
        for text in ("LO1", "LO2", "Midterm", "Project"):
            self.assertContains(response, text)

    def test_menu_marks_my_courses_on_inner_pages(self):
        link = f'<a href="{reverse("academics:course_list")}" aria-current="page">'
        self.assertContains(self.client.get(self.url("offering_detail")), link, count=1)


class LearningOutcomeTests(CourseSetupTestCase):
    def test_add_suggests_the_next_number_and_saves(self):
        self.assertEqual(self.client.get(self.url("lo_add")).context["form"]["number"].value(), 3)
        response = self.client.post(self.url("lo_add"), {"number": 3, "description": "Tests software."})
        self.assertRedirects(response, self.url("offering_detail"))
        self.assertTrue(self.cse311.course.learning_outcomes.filter(number=3, description="Tests software.").exists())

    def test_duplicate_number_is_an_error_on_add_and_edit(self):
        data = {"number": 2, "description": "Copy"}
        for url in (self.url("lo_add"), self.url("lo_edit", pk=self.lo1.pk)):
            with self.subTest(url=url):
                self.assertContains(self.client.post(url, data), "Bu derste LO2 zaten var.")
        self.assertEqual(self.cse311.course.learning_outcomes.count(), 2)

    def test_edit_keeps_its_own_number(self):
        self.client.post(self.url("lo_edit", pk=self.lo1.pk), {"number": 1, "description": "New text"})
        self.lo1.refresh_from_db()
        self.assertEqual(self.lo1.description, "New text")

    def test_delete_asks_first_and_tells_what_else_goes(self):
        url = self.url("lo_delete", pk=self.lo1.pk)
        # LO1 feeds PO1 and is fed by the midterm and the project.
        self.assertContains(self.client.get(url), "3 ağırlık")
        self.assertTrue(LearningOutcome.objects.filter(pk=self.lo1.pk).exists())
        self.assertRedirects(self.client.post(url), self.url("offering_detail"))
        self.assertFalse(LearningOutcome.objects.filter(pk=self.lo1.pk).exists())


class AssessmentTests(CourseSetupTestCase):
    def post(self, name, data, **kwargs):
        return self.client.post(
            self.url(name, **kwargs), {"name": "Quiz 1", "kind": "quiz", "max_score": "20", "date": "", **data}
        )

    def test_add_accepts_a_decimal_comma(self):
        self.assertRedirects(self.post("assessment_add", {"max_score": "12,5"}), self.url("offering_detail"))
        self.assertEqual(self.cse311.assessments.get(name="Quiz 1").max_score, Decimal("12.5"))

    def test_duplicate_name_is_an_error(self):
        self.assertContains(self.post("assessment_add", {"name": "Midterm"}), "Bu derste bu adla bir değerlendirme var.")
        self.assertEqual(self.cse311.assessments.filter(name="Midterm").count(), 1)

    def test_max_score_cannot_drop_below_an_existing_grade(self):
        highest = Grade.objects.filter(assessment=self.midterm).order_by("-score").first().score  # 100
        response = self.post("assessment_edit", {"name": "Midterm", "max_score": highest - 1}, pk=self.midterm.pk)
        self.assertContains(response, "Girilmiş en yüksek not 100.")
        self.midterm.refresh_from_db()
        self.assertEqual(self.midterm.max_score, Decimal("100"))

    def test_assessment_with_grades_cannot_be_deleted(self):
        before = Grade.objects.count()
        url = self.url("assessment_delete", pk=self.midterm.pk)
        self.assertContains(self.client.get(url), "4 not")
        response = self.client.post(url, follow=True)
        self.assertContains(response, "silinemez")
        self.assertTrue(Assessment.objects.filter(pk=self.midterm.pk).exists())
        self.assertEqual(Grade.objects.count(), before)

    def test_assessment_without_grades_can_be_deleted(self):
        quiz = Assessment.objects.create(offering=self.cse311, name="Quiz 9")
        self.client.post(self.url("assessment_delete", pk=quiz.pk))
        self.assertFalse(Assessment.objects.filter(pk=quiz.pk).exists())


class CacheInvalidationTests(CourseSetupTestCase):
    """Anything that can change a score must drop the cached scores of the department."""

    def test_changes_invalidate_the_department(self):
        quiz = Assessment.objects.create(offering=self.cse311, name="Quiz 9")
        requests = [
            (self.url("lo_edit", pk=self.lo1.pk), {"number": 1, "description": "x"}),
            (self.url("assessment_edit", pk=quiz.pk), {"name": "Quiz 9", "kind": "quiz", "max_score": "50"}),
            (self.url("assessment_delete", pk=quiz.pk), {}),
            (self.url("lo_delete", pk=self.lo1.pk), {}),
        ]
        for url, data in requests:
            with self.subTest(url=url), patch("academics.views.invalidate_department") as invalidate:
                with self.captureOnCommitCallbacks(execute=True):
                    self.assertEqual(self.client.post(url, data).status_code, 302)
                invalidate.assert_called_once_with(self.cse311.course.department_id)
