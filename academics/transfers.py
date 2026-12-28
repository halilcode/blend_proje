import csv
import io
import json
import re
import uuid
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _, gettext_lazy

from .grades import save_grades
from .models import Assessment, AuditLog, Grade, ImportBatch, SyllabusVersion
from .policies import teaching_offering
from .syllabus_mapping import apply_syllabus_mappings
from .syllabus_setup import SetupForm, apply_setup, code_key, read_syllabus


# Headers seen in real class lists, compared without case, accents of "ı/İ", spaces or underscores.
STUDENT_HEADERS = {"studentnumber", "studentno", "studentid", "ogrencino", "ogrencinumarasi", "numara", "no"}
POINTS_HEADERS = {"points", "score", "grade", "mark", "not", "notu", "puan"}


class GradeUpload(forms.Form):
    file = forms.FileField(label=gettext_lazy("File"))
    student_column = forms.CharField(label=gettext_lazy("Student column"), initial="student_number", max_length=100)
    points_column = forms.CharField(label=gettext_lazy("Points column"), initial="points", max_length=100)


def file_rows(upload):
    if upload.size > 2_000_000:
        raise ValidationError(_("The grade file exceeds 2 MB."))
    name = upload.name.lower()
    if name.endswith(".csv"):
        content = upload.read()
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("cp1254")  # "CSV" saved by Turkish Excel
        first_line = text.partition("\n")[0]
        delimiter = max(",;\t", key=first_line.count)
        yield from csv.reader(io.StringIO(text), delimiter=delimiter)
    elif name.endswith(".xlsx"):
        from openpyxl import load_workbook
        workbook = load_workbook(upload, read_only=True, data_only=True)
        try:
            yield from workbook.active.iter_rows(values_only=True)
        finally:
            workbook.close()
    else:
        raise ValidationError(_("Choose a CSV or XLSX file."))


def header_key(value):
    text = str(value if value is not None else "").strip().casefold().translate(str.maketrans("ıöüçşğ", "ioucsg"))
    return re.sub(r"[^a-z0-9]", "", text.replace("i̇", "i"))


def find_column(headers, requested, aliases):
    """The named column, or the only column whose header is a known alias."""
    if headers.count(requested) == 1:
        return headers.index(requested)
    matches = [index for index, header in enumerate(headers) if header_key(header) in aliases]
    if len(matches) != 1 or requested in headers:
        raise ValidationError(_("Each mapped column must occur exactly once in the header."))
    return matches[0]


def clean_identifier(value):
    """Excel stores 2021001 as a number, which arrives as 2021001.0."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def clean_points(value):
    """Turkish files write 90,5. A dot in the same value would make it ambiguous, so leave that alone."""
    if isinstance(value, str) and "." not in value:
        return value.strip().replace(",", ".")
    return value


def preview_grades(upload, offering, assessment, student_column, points_column):
    roster = {row.student.student_number: row for row in offering.enrollment_set.filter(archived=False).select_related("student")}
    revisions = dict(Grade.objects.filter(assessment=assessment).values_list("enrollment_id", "revision"))
    iterator = iter(file_rows(upload))
    headers = ["" if cell is None else str(cell).strip() for cell in next(iterator, ())]
    student_index = find_column(headers, student_column, STUDENT_HEADERS)
    points_index = find_column(headers, points_column, POINTS_HEADERS)
    if student_index == points_index:
        raise ValidationError(_("Each mapped column must occur exactly once in the header."))
    grade_field = forms.DecimalField(min_value=0, max_value=assessment.maximum, max_digits=8, decimal_places=2)
    seen, errors, records = set(), [], []
    for number, row in enumerate(iterator, 2):
        if number > 2001:
            raise ValidationError(_("Import up to 2,000 rows per file."))
        if not any(cell is not None and cell != "" for cell in row):
            continue
        try:
            identifier = clean_identifier(row[student_index])
            if identifier in seen:
                raise ValidationError(_("Duplicate student %(number)s.") % {"number": identifier})
            seen.add(identifier)
            enrollment = roster.get(identifier)
            if not enrollment:
                raise ValidationError(_("Student %(number)s is not enrolled in this offering.") % {"number": identifier})
            points = grade_field.clean(clean_points(row[points_index]))
            records.append([enrollment.pk, identifier, str(points), revisions.get(enrollment.pk, 0)])
        except IndexError:
            errors.append(_("Row %(row)s: Missing a mapped cell.") % {"row": number})
        except ValidationError as exc:
            errors.append(_("Row %(row)s: %(problem)s") % {"row": number, "problem": " ".join(exc.messages)})
    if not records and not errors:
        errors.append(_("The file contains no grade rows."))
    return records, errors


@login_required
def grade_import(request, pk, assessment_id):
    offering = teaching_offering(request.user, pk)
    assessment = get_object_or_404(Assessment, pk=assessment_id, offering=offering)
    if request.GET.get("template") == "csv":
        return HttpResponse("student_number,points\r\n", content_type="text/csv",
                            headers={"Content-Disposition": 'attachment; filename="grades.csv"'})
    if request.GET.get("template") == "xlsx":
        from openpyxl import Workbook
        book = Workbook()
        book.active.append(["student_number", "points"])
        buffer = io.BytesIO()
        book.save(buffer)
        return HttpResponse(buffer.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            headers={"Content-Disposition": 'attachment; filename="grades.xlsx"'})
    form = GradeUpload(request.POST if request.FILES else None, request.FILES or None)
    records, errors, token = [], [], ""
    if request.method == "POST" and request.POST.get("token"):
        draft = request.session.get("grade_preview", {})
        if (draft.get("token"), draft.get("assessment")) != (request.POST["token"], assessment.pk):
            errors = [_("The preview is no longer available. Upload the file again.")]
        else:
            roster = offering.enrollment_set.in_bulk()
            try:
                changes = [(roster[enrollment], Decimal(points), version)
                           for enrollment, _, points, version in draft["records"]]
                with transaction.atomic():
                    save_grades(request.user, offering, assessment, changes)
                    batch = ImportBatch.objects.create(offering=offering, actor=request.user, filename=draft["filename"],
                                                       rows=len(changes))
                    AuditLog.objects.create(offering=offering, actor=request.user, action="Grade import committed",
                                            detail={"batch": batch.pk, "assessment": assessment.pk, "rows": len(changes)})
            except (KeyError, ValidationError):
                errors = [_("Grades or enrollment changed after preview. Upload the file again.")]
            else:
                request.session.pop("grade_preview", None)
                messages.success(request, _("%(count)s grades imported.") % {"count": len(changes)})
                return redirect("grade-import", pk=pk, assessment_id=assessment_id)
    elif form.is_valid():
        request.session.pop("grade_preview", None)
        upload = form.cleaned_data["file"]
        try:
            records, errors = preview_grades(upload, offering, assessment, form.cleaned_data["student_column"],
                                             form.cleaned_data["points_column"])
        except ValidationError as exc:
            errors = exc.messages
        except Exception:
            errors = [_("The file could not be read as the selected format.")]
        if records and not errors:
            token = uuid.uuid4().hex
            request.session["grade_preview"] = {
                "token": token, "assessment": assessment.pk, "filename": upload.name, "records": records,
            }
    if request.method == "POST" and (errors or (form.is_bound and form.errors)):
        AuditLog.objects.create(offering=offering, actor=request.user, action="Grade import rejected",
                                detail={"assessment": assessment.pk, "issue_count": len(errors) or len(form.errors)})
    return render(request, "grade_import.html", {
        "offering": offering, "assessment": assessment, "form": form, "records": records,
        "errors": errors, "token": token, "history": offering.importbatch_set.order_by("-created_at")[:15],
    })


def parse_syllabus(text):
    patterns = {
        "course_code": r"^Course code:\s*(.+)$", "course_title": r"^Course title:\s*(.+)$",
        "learning_outcomes": r"^LO\s+\d+:\s*(.+)$",
        "assessments": r"^Assessment:\s*(.+)$", "mappings": r"^Mapping:\s*(.+)$",
    }
    result = {key: re.findall(pattern, text, re.M | re.I) for key, pattern in patterns.items()}
    if not any(result.values()):
        raise ValidationError(_("Unsupported syllabus layout. Use the labeled sample format."))
    return result


@login_required
def syllabus(request, pk):
    offering = teaching_offering(request.user, pk)
    draft = setup = None
    other_course = ""
    errors = []
    if request.method == "POST" and request.POST.get("action") == "setup":
        setup = SetupForm.from_post(request.POST)
        if setup.is_valid():
            created = apply_setup(offering, request.user, setup)
            messages.success(request, _(
                "Course set up: %(outcomes)s learning outcomes, %(assessments)s assessments and %(weights)s weights added. "
                "Next, link the learning outcomes to program outcomes with LO → PO.") % created)
            return redirect("offering", pk=pk)
    elif request.method == "POST":
        try:
            if "review" in request.POST:
                draft = request.POST["review"]
                data = json.loads(draft)
                fields = {"course_code", "course_title", "learning_outcomes", "assessments", "mappings"}
                if not isinstance(data, dict) or data.keys() != fields or not all(
                    isinstance(values, list) and all(isinstance(value, str) for value in values)
                    for values in data.values()
                ):
                    raise ValidationError(_("Review must contain five labeled lists of text."))
                with transaction.atomic():
                    applied = None
                    if request.POST.get("action") == "apply":
                        applied = apply_syllabus_mappings(offering, data)
                    version = SyllabusVersion.objects.create(offering=offering, actor=request.user, content=data)
                    AuditLog.objects.create(offering=offering, actor=request.user, action="Syllabus version saved",
                                            detail={"version": version.pk, "mappings_added": applied})
                confirmation = _("Reviewed syllabus version saved.")
                if applied is not None:
                    confirmation += " " + _("%(count)s assessment-to-learning-outcome mappings added.") % {"count": applied}
                messages.success(request, confirmation)
                return redirect("syllabus", pk=pk)
            upload = request.FILES.get("file")
            if not upload or not upload.name.lower().endswith(".pdf") or upload.size > 5_000_000:
                raise ValidationError(_("Choose a text-based PDF no larger than 5 MB."))
            from pypdf import PdfReader
            from pypdf.errors import PdfReadError
            try:
                reader = PdfReader(upload)
                if reader.is_encrypted or len(reader.pages) > 30:
                    raise ValidationError(_("Use an unencrypted PDF with at most 30 pages."))
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
            except PdfReadError as exc:
                raise ValidationError(_("The selected PDF could not be read.")) from exc
            if not text.strip():
                raise ValidationError(_("The PDF has no extractable text. Scanned syllabi are unsupported."))
            found = read_syllabus(text)
            if found.outcomes or found.assessments:
                setup = SetupForm.propose(offering, found)
                if found.course_code and code_key(found.course_code) != code_key(offering.course.code):
                    other_course = found.course_code
            try:
                draft = json.dumps(parse_syllabus(text), indent=2)
            except ValidationError:
                if setup is None:
                    raise ValidationError(_(
                        "No learning outcomes or assessments were found. Lines such as \"LO 1: …\" and \"Midterm 40%\" are recognized."))
        except (ValidationError, ValueError) as exc:
            errors = exc.messages if isinstance(exc, ValidationError) else ["Review contains invalid JSON."]
    return render(request, "syllabus.html", {
        "offering": offering, "draft": draft, "errors": errors, "setup": setup, "other_course": other_course,
        "versions": offering.syllabusversion_set.order_by("-created_at")[:20],
    })
