from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render

from . import models as m
from .policies import grade_scope, is_admin, is_student, managed_offerings
from .scoring import learning_scores, profile


@login_required
def grades(request, audience):
    user = request.user
    personal = audience == "student" and is_student(user)
    oversight = audience == "department" and user.role == "head" and user.department_id
    administration = audience == "admin" and is_admin(user)
    if not (personal or oversight or administration):
        raise Http404
    entries = grade_scope(user)
    offerings = (m.Offering.objects.filter(enrollment__student=user) if personal else managed_offerings(user)).distinct()
    terms = m.Term.objects.filter(offering__in=offerings).distinct().order_by("-starts_on")
    instructors = m.User.objects.filter(teaching__in=offerings, role="instructor").distinct().order_by("last_name")
    params = request.GET
    for key, field in (("term", "enrollment__offering__term_id"), ("offering", "enrollment__offering_id"),
                       ("instructor", "enrollment__offering__instructors__pk")):
        if params.get(key, "").isdigit():
            entries = entries.filter(**{field: params[key]})
    search = params.get("q", "").strip()
    if search and not personal:
        entries = entries.filter(Q(enrollment__student__username__icontains=search)
                                 | Q(enrollment__student__first_name__icontains=search)
                                 | Q(enrollment__student__last_name__icontains=search)
                                 | Q(enrollment__student__student_number__icontains=search))
    entries = entries.select_related("enrollment__offering__course", "enrollment__offering__term",
                                     "enrollment__student", "assessment").order_by(
        "-enrollment__offering__term__starts_on", "enrollment__offering__course__code",
        "enrollment__student__username", "assessment__name")
    page = list(entries[:250])
    return render(request, "record_grades.html", {"entries": page, "personal": personal,
                                                 "show_weights": any(row.assessment.grading_weight is not None for row in page),
                                                 "offerings": offerings, "terms": terms, "instructors": instructors})


@login_required
def courses(request):
    if not is_student(request.user):
        raise Http404
    enrollments = m.Enrollment.objects.filter(student=request.user).select_related(
        "offering__course", "offering__term",
    ).prefetch_related("offering__instructors").order_by("-offering__term__starts_on", "offering__course__code")
    return render(request, "my_courses.html", {"enrollments": enrollments})


@login_required
def record(request, enrollment_id):
    user = request.user
    query = m.Enrollment.objects.select_related("offering__course", "offering__term", "student")
    if is_student(user):
        query = query.filter(student=user)
    else:
        query = query.filter(offering__in=managed_offerings(user))
        if user.role == "head" and not is_admin(user):
            query = query.filter(student__department_id=user.department_id)
    enrollment = get_object_or_404(query, pk=enrollment_id)
    offering = enrollment.offering
    grades_list = grade_scope(user).filter(enrollment=enrollment).select_related("assessment").order_by("assessment__name")
    published = m.Grade.objects.filter(enrollment=enrollment, assessment__published=True)
    sources = {(grade.enrollment_id, grade.assessment_id): grade.points for grade in published}
    links = m.AssessmentWeight.objects.filter(learning__offering=offering).select_related("assessment", "learning")
    scores = learning_scores(enrollment, sources, links, {})
    outcomes = [(item, scores.get(item.pk)) for item in offering.learningoutcome_set.order_by("code")]
    calculated = profile(enrollment.student, offering_ids=[offering.pk])
    contributions = [(row, calculated.get(row.outcome_id)) for row in
                     offering.courseweight_set.select_related("outcome").order_by("outcome__number")]
    return render(request, "course_record.html", {
        "enrollment": enrollment, "offering": offering, "grades": grades_list, "outcomes": outcomes,
        "contributions": contributions, "personal": is_student(user),
        "skip_course_tracking": is_student(user) and enrollment.archived,
    })
