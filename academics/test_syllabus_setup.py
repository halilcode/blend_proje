from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from . import models as m
from .scoring import profile
from .syllabus_setup import read_syllabus
from .test_grade_files import SeededTestCase

ENGLISH = """CSE 350 Software Testing
Course code: CSE 350
Learning Outcomes
1. Writes automated tests for a web application and
explains what they prove.
2. Plans the tests of a release.
Assessment
Midterm Exam 30%
Homework 1: 10%
Homework 2: 10%
Project (50%)
"""
TURKISH = """Ders Kodu: CSE 350
ÖÇ1: Yazılım testlerini planlar.
ÖÇ2: Otomatik test yazar ve sonuçlarını yorumlar.
Vize %40
Dönem Projesi: %20
YARIYIL SONU SINAVI %40
"""


def pdf(text):
    """A text PDF; the bundled Vera font has the Turkish letters."""
    from pathlib import Path

    import reportlab
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    pdfmetrics.registerFont(TTFont("Vera", str(Path(reportlab.__file__).with_name("fonts") / "Vera.ttf")))
    buffer = BytesIO()
    canvas = Canvas(buffer)
    canvas.setFont("Vera", 11)
    for index, line in enumerate(text.splitlines()):
        canvas.drawString(40, 800 - 18 * index, line)
    canvas.save()
    return SimpleUploadedFile("syllabus.pdf", buffer.getvalue())


class ReadSyllabusTests(SeededTestCase):
    def test_english_numbered_list_and_wrapped_line(self):
        found = read_syllabus(ENGLISH)
        self.assertEqual(found.course_code, "CSE 350")
        self.assertEqual(found.outcomes, [
            ("LO 1", "Writes automated tests for a web application and explains what they prove."),
            ("LO 2", "Plans the tests of a release."),
        ])
        self.assertEqual(found.assessments, [
            ("Midterm Exam", "Midterm", 30), ("Homework 1", "Homework", 10),
            ("Homework 2", "Homework", 10), ("Project", "Project", 50),
        ])

    def test_turkish_labels(self):
        found = read_syllabus(TURKISH)
        self.assertEqual([code for code, _ in found.outcomes], ["LO 1", "LO 2"])
        self.assertEqual([(name, kind, percent) for name, kind, percent in found.assessments], [
            ("Vize", "Midterm", 40), ("Dönem Projesi", "Project", 20), ("YARIYIL SONU SINAVI", "Final", 40),
        ])

    def test_ordinary_text_is_not_mistaken_for_an_assessment(self):
        found = read_syllabus("Attendance of 70% is required to take the final exam.\nLate homework loses 10% per day.")
        self.assertEqual((found.outcomes, found.assessments), ([], []))


class SyllabusSetupTests(SeededTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.teacher = m.User.objects.get(username="demo-instructor-1")
        course = m.Course.objects.create(department=cls.teacher.department, code="CSE 350", title="Software Testing")
        cls.empty = m.Offering.objects.create(course=course, term=m.Term.objects.get(name="Fall 2026"))
        cls.empty.instructors.add(cls.teacher)

    def setUp(self):
        self.client.force_login(self.teacher)

    def upload(self, text, offering=None):
        return self.client.post(reverse("syllabus", args=[(offering or self.empty).pk]), {"file": pdf(text)})

    def data(self, response, **changes):
        form = response.context["setup"]
        data = {name: "" if form[name].value() is None else form[name].value() for name in form.fields}
        return {**data, "action": "setup", **changes}

    def apply(self, data, offering=None):
        return self.client.post(reverse("syllabus", args=[(offering or self.empty).pk]), data)

    def test_upload_only_proposes(self):
        response = self.upload(ENGLISH)
        self.assertContains(response, "Set up the course")
        self.assertContains(response, "Plans the tests of a release.")
        self.assertFalse(self.empty.learningoutcome_set.exists())
        self.assertFalse(self.empty.assessment_set.exists())

    def test_confirming_creates_outcomes_assessments_and_weights(self):
        data = self.data(self.upload(ENGLISH), w_0_1="")  # the midterm does not measure LO 2
        self.assertRedirects(self.apply(data), reverse("offering", args=[self.empty.pk]))
        self.assertEqual(list(self.empty.learningoutcome_set.order_by("code").values_list("code", flat=True)), ["LO 1", "LO 2"])
        project = self.empty.assessment_set.get(name="Project")
        self.assertEqual((project.kind, project.grading_weight, project.maximum, project.published),
                         ("Project", 50, 100, False))
        weights = {(row.assessment.name, row.learning.code): row.weight for row in
                   m.AssessmentWeight.objects.filter(assessment__offering=self.empty)}
        self.assertEqual(len(weights), 7)
        self.assertEqual(weights["Project", "LO 2"], Decimal(".5"))
        self.assertNotIn(("Midterm Exam", "LO 2"), weights)
        self.assertEqual(self.empty.syllabusversion_set.count(), 1)
        self.assertTrue(self.empty.auditlog_set.filter(action="Course set up from syllabus").exists())

    def test_repeating_the_same_syllabus_adds_nothing(self):
        for _ in range(2):
            self.assertEqual(self.apply(self.data(self.upload(TURKISH))).status_code, 302)
        self.assertEqual((self.empty.learningoutcome_set.count(), self.empty.assessment_set.count()), (2, 3))
        self.assertEqual(m.AssessmentWeight.objects.filter(assessment__offering=self.empty).count(), 6)

    def test_course_in_use_keeps_its_scores(self):
        student = m.User.objects.get(username="demo-student")
        def scores():
            return {key: score.value for key, score in profile(student, offering_ids=[self.item.pk]).items()}
        before = scores()
        text = "LO 1: New text\nMidterm 30%\nProject 30%\nQuiz 1: 40%"
        self.assertEqual(self.apply(self.data(self.upload(text, self.item)), self.item).status_code, 302)
        self.assertTrue(self.item.assessment_set.filter(name="Quiz 1").exists())
        self.assertEqual(scores(), before)
        self.assertNotEqual(self.item.learningoutcome_set.get(code="LO 1").description, "New text")

    def test_invalid_review_saves_nothing(self):
        data = self.data(self.upload(ENGLISH))
        for bad in ({"w_0_0": "101"}, {"assessment_1": data["assessment_0"]}, {"outcome_1": "LO1"},
                    {"assessments": "9999"}, {"percent_0": "abc"}):
            with self.subTest(change=bad):
                self.assertEqual(self.apply({**data, **bad}).status_code, 200)
                self.assertFalse(self.empty.learningoutcome_set.exists())
                self.assertFalse(self.empty.assessment_set.exists())

    def test_other_course_code_is_pointed_out(self):
        self.assertContains(self.upload(ENGLISH, self.item), "CSE 350")
        self.assertContains(self.upload(ENGLISH, self.item), "is for another course")

    def test_other_roles_cannot_use_it(self):
        data = self.data(self.upload(ENGLISH))
        for username in ("demo-student", "demo-head", "demo-instructor-2"):
            self.client.force_login(m.User.objects.get(username=username))
            with self.subTest(username=username):
                self.assertEqual(self.apply(data).status_code, 404)
        self.assertFalse(self.empty.learningoutcome_set.exists())
