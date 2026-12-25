from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Max
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import role_required
from accounts.models import User
from grading.cache import invalidate_department
from grading.models import Assessment, AssessmentMapping

from .forms import AssessmentForm, LearningOutcomeForm
from .models import CourseOffering, LearningOutcome
from .weights import WeightForm, setup_warnings

instructor_only = role_required(User.Role.INSTRUCTOR)


def offerings_for(user):
    """Course offerings the user may set up: their own, or all of them for an admin."""
    offerings = CourseOffering.objects.select_related("course")
    return offerings if user.is_admin else offerings.filter(instructors=user)


def get_offering(user, offering_id):
    """404 (not 403) for someone else's course, so the address does not reveal that it exists."""
    return get_object_or_404(offerings_for(user), pk=offering_id)


@instructor_only
def course_list(request):
    """Courses the instructor teaches."""
    offerings = offerings_for(request.user).annotate(
        lo_count=Count("course__learning_outcomes", distinct=True),
        assessment_count=Count("assessments", distinct=True),
        student_count=Count("enrollments", distinct=True),
    )
    return render(request, "academics/course_list.html", {"offerings": offerings})


@instructor_only
def offering_detail(request, offering_id):
    offering = get_offering(request.user, offering_id)
    return render(request, "academics/offering_detail.html", {
        "offering": offering,
        "learning_outcomes": offering.course.learning_outcomes.all(),
        "assessments": offering.assessments.annotate(grade_count=Count("grades")),
        "is_shared": offering.course.offerings.exclude(pk=offering.pk).exists(),
        "warnings": setup_warnings(offering),
    })


@instructor_only
def weights(request, offering_id):
    """Assessment → LO and LO → PO weights of the course, saved together."""
    offering = get_offering(request.user, offering_id)
    form = WeightForm(offering, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            _scores_changed(offering)
        messages.success(request, "Ağırlıklar kaydedildi.")
        return redirect("academics:offering_detail", offering_id=offering.pk)
    return render(request, "academics/weights.html", {"offering": offering, "form": form})


# --- Learning outcomes ----------------------------------------------------------


@instructor_only
def lo_add(request, offering_id):
    offering = get_offering(request.user, offering_id)
    last = offering.course.learning_outcomes.aggregate(last=Max("number"))["last"] or 0
    form = LearningOutcomeForm(
        request.POST or None, instance=LearningOutcome(course=offering.course), initial={"number": last + 1}
    )
    return _save_form(request, offering, form, "Öğrenme çıktısı ekle")


@instructor_only
def lo_edit(request, offering_id, pk):
    offering = get_offering(request.user, offering_id)
    outcome = get_object_or_404(offering.course.learning_outcomes, pk=pk)
    form = LearningOutcomeForm(request.POST or None, instance=outcome)
    return _save_form(request, offering, form, f"{outcome.code} düzenle")


@instructor_only
def lo_delete(request, offering_id, pk):
    offering = get_offering(request.user, offering_id)
    outcome = get_object_or_404(offering.course.learning_outcomes, pk=pk)
    weights = outcome.po_mappings.count() + outcome.assessment_mappings.count()
    warning = f"Bu öğrenme çıktısına bağlı {weights} ağırlık da silinir ve PO puanları yeniden hesaplanır."
    return _delete(request, offering, outcome, outcome.code, warning if weights else "")


# --- Assessments ----------------------------------------------------------------


@instructor_only
def assessment_add(request, offering_id):
    offering = get_offering(request.user, offering_id)
    form = AssessmentForm(request.POST or None, instance=Assessment(offering=offering))
    return _save_form(request, offering, form, "Değerlendirme ekle")


@instructor_only
def assessment_edit(request, offering_id, pk):
    offering = get_offering(request.user, offering_id)
    assessment = get_object_or_404(offering.assessments, pk=pk)
    form = AssessmentForm(request.POST or None, instance=assessment)
    return _save_form(request, offering, form, f"{assessment.name} düzenle")


@instructor_only
def assessment_delete(request, offering_id, pk):
    """Deleting an assessment would delete its grades too, so one with grades is refused."""
    offering = get_offering(request.user, offering_id)
    assessment = get_object_or_404(offering.assessments, pk=pk)
    grades = assessment.grades.count()
    blocked = f"Bu değerlendirmeye {grades} not girilmiş, bu yüzden silinemez." if grades else ""
    weights = AssessmentMapping.objects.filter(assessment=assessment).count()
    warning = f"Bu değerlendirmenin {weights} ağırlığı da silinir." if weights else ""
    return _delete(request, offering, assessment, assessment.name, warning, blocked)


# --- Shared steps ---------------------------------------------------------------


def _scores_changed(offering):
    department_id = offering.course.department_id
    transaction.on_commit(lambda: invalidate_department(department_id))


def _save_form(request, offering, form, title):
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            _scores_changed(offering)
        messages.success(request, "Kaydedildi.")
        return redirect("academics:offering_detail", offering_id=offering.pk)
    return render(request, "academics/form.html", {"offering": offering, "form": form, "title": title})


def _delete(request, offering, obj, name, warning, blocked=""):
    if request.method == "POST":
        if blocked:
            messages.error(request, blocked)
        else:
            with transaction.atomic():
                obj.delete()
                _scores_changed(offering)
            messages.success(request, f"{name} silindi.")
        return redirect("academics:offering_detail", offering_id=offering.pk)
    return render(request, "academics/confirm_delete.html", {
        "offering": offering, "name": name, "warning": warning, "blocked": blocked,
    })
