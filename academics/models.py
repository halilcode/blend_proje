from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class Department(models.Model):
    name = models.CharField(max_length=150, unique=True)

    def __str__(self):
        return self.name


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", _("Student")
        INSTRUCTOR = "instructor", _("Instructor")
        HEAD = "head", _("Department head")
        ADMIN = "admin", _("System administrator")

    role = models.CharField(max_length=12, choices=Role, default=Role.STUDENT)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.PROTECT)
    student_number = models.CharField(max_length=24, unique=True, null=True, blank=True)
    cohort = models.CharField(max_length=16, blank=True)
    instructor_identifier = models.CharField(max_length=24, unique=True, null=True, blank=True)
    demo_key = models.CharField(max_length=32, unique=True, null=True, blank=True, editable=False)


class Course(models.Model):
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    code = models.CharField(max_length=20)
    title = models.CharField(max_length=150)
    credits = models.PositiveSmallIntegerField(null=True, blank=True)
    ects = models.PositiveSmallIntegerField(null=True, blank=True)
    archived = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["department", "code"], name="department_code")]

    def __str__(self):
        return f"{self.code} · {self.title}"


class Term(models.Model):
    name = models.CharField(max_length=40, unique=True)
    starts_on = models.DateField(unique=True)

    def __str__(self):
        return self.name


class Offering(models.Model):
    course = models.ForeignKey(Course, on_delete=models.PROTECT)
    term = models.ForeignKey(Term, on_delete=models.PROTECT)
    section = models.CharField(max_length=12, default="01")
    instructors = models.ManyToManyField(User, related_name="teaching", blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["course", "term", "section"], name="course_section")]

    def __str__(self):
        return f"{self.course.code} · {self.term} · {self.section}"


class Enrollment(models.Model):
    archived = models.BooleanField(default=False)
    offering = models.ForeignKey(Offering, on_delete=models.PROTECT)
    student = models.ForeignKey(User, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["offering", "student"], name="unique_enrollment")]

    def __str__(self):
        return f"{self.student} · {self.offering}"


class ProgramOutcome(models.Model):
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    number = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    archived = models.BooleanField(default=False)
    title = models.CharField(max_length=100)
    description = models.TextField()
    threshold = models.DecimalField(max_digits=5, decimal_places=2, default=70,
                                    validators=[MinValueValidator(0), MaxValueValidator(100)])

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["department", "number"], name="department_po"),
            models.CheckConstraint(condition=Q(number__gte=1), name="po_number_range"),
            models.CheckConstraint(condition=Q(threshold__gte=0, threshold__lte=100), name="threshold_range"),
        ]

    def __str__(self):
        return f"PO {self.number} · {self.title}"


class LearningOutcome(models.Model):
    offering = models.ForeignKey(Offering, on_delete=models.PROTECT)
    code = models.CharField(max_length=16)
    description = models.TextField()
    archived = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["offering", "code"], name="offering_lo")]

    def __str__(self):
        return self.code


class Assessment(models.Model):
    offering = models.ForeignKey(Offering, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    maximum = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0.01)])
    published = models.BooleanField(default=False)
    kind = models.CharField(max_length=40, blank=True, help_text="Midterm, quiz, project, or a custom type.")
    assessment_date = models.DateField(null=True, blank=True)
    grading_weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True,
                                         validators=[MinValueValidator(0), MaxValueValidator(100)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["offering", "name"], name="assessment_name"),
            models.CheckConstraint(condition=Q(maximum__gt=0), name="assessment_maximum_positive"),
        ]

    def __str__(self):
        return self.name


class Grade(models.Model):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.PROTECT)
    assessment = models.ForeignKey(Assessment, on_delete=models.PROTECT)
    points = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    revision = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["enrollment", "assessment"], name="unique_grade"),
            models.CheckConstraint(condition=Q(points__gte=0), name="grade_nonnegative"),
        ]

    def clean(self):
        if self.enrollment_id and self.assessment_id:
            if self.enrollment.offering_id != self.assessment.offering_id:
                raise ValidationError("Enrollment and assessment must share an offering.")
            if self.points is not None and self.points > self.assessment.maximum:
                raise ValidationError({"points": "Points exceed the assessment maximum."})


class AssessmentWeight(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.PROTECT, related_name="lo_weights")
    learning = models.ForeignKey(LearningOutcome, on_delete=models.PROTECT, related_name="assessment_weights")
    weight = models.DecimalField(max_digits=5, decimal_places=4,
                                 validators=[MinValueValidator(0), MaxValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["assessment", "learning"], name="assessment_lo_weight"),
            models.CheckConstraint(condition=Q(weight__gte=0, weight__lte=1), name="assessment_weight_range"),
        ]

    def clean(self):
        if self.assessment_id and self.learning_id and self.assessment.offering_id != self.learning.offering_id:
            raise ValidationError("Assessment and learning outcome must share an offering.")


    def __str__(self):
        return f"{self.assessment} → {self.learning}"


class OutcomeWeight(models.Model):
    learning = models.ForeignKey(LearningOutcome, on_delete=models.PROTECT, related_name="po_weights")
    outcome = models.ForeignKey(ProgramOutcome, on_delete=models.PROTECT)
    weight = models.DecimalField(max_digits=5, decimal_places=4,
                                 validators=[MinValueValidator(0), MaxValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["learning", "outcome"], name="lo_po_weight"),
            models.CheckConstraint(condition=Q(weight__gte=0, weight__lte=1), name="outcome_weight_range"),
        ]

    def clean(self):
        if self.learning_id and self.outcome_id and (
            self.learning.offering.course.department_id != self.outcome.department_id
        ):
            raise ValidationError("Learning and program outcomes must share a department.")


    def __str__(self):
        return f"{self.learning} → {self.outcome}"


class CourseWeight(models.Model):
    offering = models.ForeignKey(Offering, on_delete=models.PROTECT)
    outcome = models.ForeignKey(ProgramOutcome, on_delete=models.PROTECT)
    weight = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["offering", "outcome"], name="offering_po_weight"),
            models.CheckConstraint(condition=Q(weight__gte=1, weight__lte=5), name="course_weight_range"),
        ]

    def clean(self):
        if self.offering_id and self.outcome_id and self.offering.course.department_id != self.outcome.department_id:
            raise ValidationError("Offering and program outcome must share a department.")


    def __str__(self):
        return str(self.outcome)


class ImportBatch(models.Model):
    offering = models.ForeignKey(Offering, on_delete=models.PROTECT)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    filename = models.CharField(max_length=255)
    rows = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class SyllabusVersion(models.Model):
    offering = models.ForeignKey(Offering, on_delete=models.PROTECT)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    content = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)


class AuditLog(models.Model):
    offering = models.ForeignKey(Offering, on_delete=models.PROTECT, null=True, blank=True)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    action = models.CharField(max_length=80)
    detail = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["offering", "-created_at"])]



class LoginAttemptWindow(models.Model):
    identity = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)
class DashboardVisit(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="dashboard_visits")
    previous_login_at = models.DateTimeField(null=True)
    started_at = models.DateTimeField()
    snapshot = models.JSONField(default=dict)
    baseline = models.JSONField(default=dict)

    class Meta:
        indexes = [models.Index(fields=["user", "-started_at", "-id"])]


class ActivityRead(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    event_key = models.CharField(max_length=120)
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "event_key"], name="unique_activity_read")]



class ActivityPolicy(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    peer_sharing_enabled = models.BooleanField(default=False)
    retention_days = models.PositiveSmallIntegerField(default=90, validators=[MinValueValidator(14), MaxValueValidator(365)])


class UserPresence(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="presence")
    last_active_at = models.DateTimeField(null=True, db_index=True)
    last_heartbeat_at = models.DateTimeField(null=True)
    show_online = models.BooleanField(default=False)
    share_last_seen = models.BooleanField(default=False)
    hide_peer_presence = models.BooleanField(default=False)


class CourseActivity(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    offering = models.ForeignKey(Offering, on_delete=models.CASCADE)
    first_accessed_at = models.DateTimeField(null=True)
    last_accessed_at = models.DateTimeField(null=True)
    last_interaction_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["offering", "user"], name="unique_course_activity")]
        indexes = [models.Index(fields=["offering", "-last_interaction_at"])]


class CourseDailyActivity(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    offering = models.ForeignKey(Offering, on_delete=models.CASCADE)
    activity_date = models.DateField(db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["offering", "activity_date", "user"], name="unique_course_activity_day")]



class ScoreRefresh(models.Model):
    """When the stored outcome scores were last recalculated, so readers can see their age."""

    refreshed_at = models.DateTimeField(db_index=True)
    rows = models.PositiveIntegerField()
    milliseconds = models.PositiveIntegerField()
