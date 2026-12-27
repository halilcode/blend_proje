"""Set up a course from its syllabus: read the PDF text, let the instructor correct it, then save."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from .models import Assessment, AssessmentWeight, AuditLog, LearningOutcome, Offering, SyllabusVersion

MAX_OUTCOMES, MAX_ASSESSMENTS = 20, 15


def fold(text):
    """Lower case that treats Turkish and English letters alike: SINAVI, sınavı → sinavi."""
    return text.casefold().replace("i̇", "i").translate(str.maketrans("ıöüçşğ", "ioucsg"))


OUTCOME = re.compile(
    r"^(?:lo|clo|oc|doc|ogrenme ciktisi|learning outcome)\s*[-#]?\s*(\d{1,2})\s*[:.)\-–]?\s+\S")
OUTCOME_HEADING = re.compile(r"(learning outcomes|ogrenme ciktilari|ogrenim ciktilari|ders(in)? ciktilari)\s*:?$")
NUMBERED = re.compile(r"^(\d{1,2})\s*[.)\-–]\s+(\S.*)$")
COURSE_CODE = re.compile(r"^(?:course code|ders kodu)\s*:?\s*(.+)$")
KINDS = [
    ("Midterm", r"mid-?term|ara sinav|vize"),
    ("Final", r"final|yariyil sonu|donem sonu"),
    ("Project", r"project|proje"),
    ("Quiz", r"quiz|kisa sinav"),
    ("Homework", r"homework|assignment|odev"),
    ("Lab", r"\blab\b|\blabs\b|laborat"),
    ("Presentation", r"presentation|sunum"),
    ("Participation", r"participation|attendance|katilim|devam"),
]
# A short name, then one percentage, and nothing after it: "Midterm 30%", "Project (50%)", "Vize: %40".
ASSESSMENT = re.compile(r"^(?:assessment:\s*)?(?P<name>[^%]{2,60}?)\s*[:(\-–]*\s*(?:%\s*(?P<a>\d{1,3})|(?P<b>\d{1,3})\s*%)\s*\)?$", re.I)
MAPPING = re.compile(r"^mapping:\s*(.+?)\s*->\s*lo\s*(\d{1,2})\s*=\s*(\d{1,3}(?:\.\d+)?)\s*%$", re.I)


@dataclass
class Syllabus:
    course_code: str = ""
    outcomes: list = field(default_factory=list)      # (code, description)
    assessments: list = field(default_factory=list)   # (name, kind, percent)
    mappings: dict = field(default_factory=dict)      # (assessment name, code) → percent, if the syllabus has them


def read_syllabus(text):
    """Find outcomes and graded work. Anything unclear is left out for the instructor to add."""
    found = Syllabus()
    outcomes, assessments = {}, {}
    in_list, open_number = False, None
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        plain = fold(line)
        if not line:
            continue
        if match := COURSE_CODE.match(plain):
            found.course_code = line[match.start(1):].strip()
        elif match := MAPPING.match(line):
            found.mappings[fold(match[1]), f"LO {int(match[2])}"] = Decimal(match[3])
        elif match := OUTCOME.match(plain):
            open_number = int(match[1])
            outcomes.setdefault(open_number, line[match.end() - 1:])
            continue
        elif OUTCOME_HEADING.search(plain):
            in_list, open_number = True, None
            continue
        elif in_list and (match := NUMBERED.match(line)):
            open_number = int(match[1])
            outcomes.setdefault(open_number, match[2])
            continue
        elif open_number is not None and line[0].islower():
            outcomes[open_number] += " " + line  # the PDF wrapped the sentence
            continue
        elif match := ASSESSMENT.match(line):
            name = match["name"].strip(" :-–(")
            kind = next((kind for kind, words in KINDS if re.search(words, fold(name))), None)
            percent = int(match["a"] or match["b"])
            if kind and len(name.split()) <= 5 and 0 < percent <= 100:
                assessments.setdefault(fold(name), (name, kind, percent))
        in_list, open_number = False, None
    found.outcomes = [(f"LO {number}", text) for number, text in sorted(outcomes.items())][:MAX_OUTCOMES]
    found.assessments = list(assessments.values())[:MAX_ASSESSMENTS]
    return found


def code_key(code):
    return re.sub(r"\s+", "", fold(code))


class SetupForm(forms.Form):
    """
    The editable proposal: outcomes, assessments and one weight per pair.
    Rows without a code or a name are ignored, so clearing one leaves it out.
    """

    outcomes = forms.IntegerField(min_value=0, max_value=MAX_OUTCOMES + 1, widget=forms.HiddenInput)
    assessments = forms.IntegerField(min_value=0, max_value=MAX_ASSESSMENTS + 1, widget=forms.HiddenInput)

    def __init__(self, *args, rows, columns, **kwargs):
        super().__init__(*args, **kwargs)
        self.rows, self.columns = rows, columns
        percent = {"min_value": 0, "max_value": 100, "max_digits": 5, "decimal_places": 2, "required": False}
        for i in range(rows):
            self.fields[f"outcome_{i}"] = forms.CharField(max_length=16, required=False, label=_("Code"))
            self.fields[f"description_{i}"] = forms.CharField(
                max_length=1000, required=False, label=_("Description"), widget=forms.Textarea(attrs={"rows": 2}))
        for j in range(columns):
            self.fields[f"assessment_{j}"] = forms.CharField(max_length=100, required=False, label=_("Name"))
            self.fields[f"kind_{j}"] = forms.CharField(max_length=40, required=False, label=_("Type"))
            self.fields[f"percent_{j}"] = forms.DecimalField(label=_("Share of course grade (%)"), **percent)
            for i in range(rows):
                label = f"{_('Assessment')} {j + 1} → {_('Learning outcome')} {i + 1}"
                self.fields[f"w_{j}_{i}"] = forms.DecimalField(
                    label=label, widget=forms.NumberInput(attrs={"aria-label": label}), **percent)

    @classmethod
    def propose(cls, offering, found):
        codes = {code_key(row.code): row for row in offering.learningoutcome_set.all()}
        names = {fold(row.name): row for row in offering.assessment_set.all()}
        links = {(link.assessment_id, link.learning_id): link.weight * 100 for link in
                 AssessmentWeight.objects.filter(assessment__offering=offering)}
        rows, columns = len(found.outcomes) + 1, len(found.assessments) + 1  # one empty row each
        initial = {"outcomes": rows, "assessments": columns}
        for i, (code, description) in enumerate(found.outcomes):
            existing = codes.get(code_key(code))
            initial[f"outcome_{i}"] = existing.code if existing else code
            initial[f"description_{i}"] = existing.description if existing else description
        for j, (name, kind, percent) in enumerate(found.assessments):
            assessment = names.get(fold(name))
            initial[f"assessment_{j}"] = assessment.name if assessment else name
            initial[f"kind_{j}"], initial[f"percent_{j}"] = kind, percent
            for i, (code, _description) in enumerate(found.outcomes):
                outcome = codes.get(code_key(code))
                if assessment and outcome:  # both in use: show today's weight, propose nothing new
                    weight = links.get((assessment.pk, outcome.pk))
                elif found.mappings:
                    weight = found.mappings.get((fold(name), code))
                else:
                    weight = percent
                initial[f"w_{j}_{i}"] = Decimal(weight).normalize().__format__("f") if weight else None
        return cls(initial=initial, rows=rows, columns=columns)

    @classmethod
    def from_post(cls, data):
        def count(name, limit):
            value = data.get(name, "")
            return min(int(value), limit) if value.isascii() and value.isdigit() and len(value) < 4 else 0
        return cls(data, rows=count("outcomes", MAX_OUTCOMES + 1), columns=count("assessments", MAX_ASSESSMENTS + 1))

    def clean(self):
        data = super().clean()
        for prefix, count, key in (("outcome", self.rows, code_key), ("assessment", self.columns, fold)):
            seen = set()
            for index in range(count):
                value = key(data.get(f"{prefix}_{index}") or "")
                if value and value in seen:
                    self.add_error(f"{prefix}_{index}", _("This is listed twice."))
                seen.add(value)
        for i in range(self.rows):
            if data.get(f"outcome_{i}") and not data.get(f"description_{i}"):
                self.add_error(f"description_{i}", _("Describe this learning outcome."))
        if not any(data.get(f"outcome_{i}") for i in range(self.rows)) and not any(
                data.get(f"assessment_{j}") for j in range(self.columns)):
            raise ValidationError(_("Add at least one learning outcome or assessment."))
        return data

    # For the template
    def outcome_rows(self):
        return [(self[f"outcome_{i}"], self[f"description_{i}"]) for i in range(self.rows)]

    def assessment_rows(self):
        return [(self[f"assessment_{j}"], self[f"kind_{j}"], self[f"percent_{j}"],
                 [self[f"w_{j}_{i}"] for i in range(self.rows)]) for j in range(self.columns)]


@transaction.atomic
def apply_setup(offering, actor, form):
    """
    Create what is missing. Existing outcomes, assessments and weights stay as they
    are, so a course that already has grades keeps its scores.
    """
    data = form.cleaned_data
    Offering.objects.select_for_update().get(pk=offering.pk)
    codes = {code_key(row.code): row for row in offering.learningoutcome_set.all()}
    names = {fold(row.name): row for row in offering.assessment_set.all()}
    created = {"outcomes": 0, "assessments": 0, "weights": 0}
    outcomes, assessments = {}, {}
    for i in range(form.rows):
        code = data.get(f"outcome_{i}")
        if not code:
            continue
        outcomes[i] = codes.get(code_key(code))
        if outcomes[i] is None:
            outcomes[i] = LearningOutcome.objects.create(
                offering=offering, code=code, description=data[f"description_{i}"])
            created["outcomes"] += 1
    for j in range(form.columns):
        name = data.get(f"assessment_{j}")
        if not name:
            continue
        assessments[j] = names.get(fold(name))
        if assessments[j] is None:
            assessments[j] = Assessment.objects.create(
                offering=offering, name=name, kind=data[f"kind_{j}"], maximum=100, grading_weight=data[f"percent_{j}"])
            created["assessments"] += 1
        for i, outcome in outcomes.items():
            if data[f"w_{j}_{i}"]:
                _link, is_new = AssessmentWeight.objects.get_or_create(
                    assessment=assessments[j], learning=outcome, defaults={"weight": data[f"w_{j}_{i}"] / 100})
                created["weights"] += is_new
    version = SyllabusVersion.objects.create(offering=offering, actor=actor, content={
        "learning_outcomes": [f"{row.code}: {row.description}" for row in outcomes.values()],
        "assessments": [row.name for row in assessments.values()],
    })
    AuditLog.objects.create(offering=offering, actor=actor, action="Course set up from syllabus",
                            detail={"version": version.pk, **created})
    return created
