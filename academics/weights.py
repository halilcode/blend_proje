"""The weight table of a course (assessment → LO and LO → PO) and its setup warnings."""

from decimal import Decimal, InvalidOperation

from django import forms
from django.db import transaction
from django.utils.formats import sanitize_separators

from grading.models import AssessmentMapping

from .models import Course, LearningOutcomeMapping


def _tidy(weight):
    """60.00 → 60, 62.50 → 62.5"""
    return int(weight) if weight == weight.to_integral_value() else weight.normalize()


class WeightForm(forms.Form):
    """
    One field per cell: a_<lo>_<assessment> and p_<lo>_<po>. Empty or 0 = not linked.

    Fields exist only for the course's own rows and columns, so a forged field
    name for another course is ignored.
    """

    def __init__(self, offering, data=None):
        self.offering = offering
        self.outcomes = list(offering.course.learning_outcomes.all())
        self.assessments = list(offering.assessments.all())
        self.program_outcomes = list(offering.course.department.program_outcomes.all())
        super().__init__(data)
        for lo in self.outcomes:
            for assessment in self.assessments:
                self._add_cell(f"a_{lo.pk}_{assessment.pk}", f"{assessment.name} → {lo.code}")
            for po in self.program_outcomes:
                self._add_cell(f"p_{lo.pk}_{po.pk}", f"{lo.code} → {po.code}")
        for mapping in self._assessment_mappings():
            self.initial[f"a_{mapping.learning_outcome_id}_{mapping.assessment_id}"] = _tidy(mapping.weight)
        for mapping in self._po_mappings():
            self.initial[f"p_{mapping.learning_outcome_id}_{mapping.program_outcome_id}"] = _tidy(mapping.weight)

    def _add_cell(self, name, label):
        problem = "0 ile 100 arasında bir sayı yazın."
        self.fields[name] = forms.DecimalField(
            label=label, required=False, min_value=0, max_value=100, max_digits=5, decimal_places=2, localize=True,
            widget=forms.TextInput(attrs={"inputmode": "decimal", "aria-label": label, "autocomplete": "off"}),
            error_messages={"invalid": problem, "min_value": problem, "max_value": problem},
        )

    def _assessment_mappings(self):
        return AssessmentMapping.objects.filter(assessment__offering=self.offering)

    def _po_mappings(self):
        return LearningOutcomeMapping.objects.filter(learning_outcome__course=self.offering.course)

    # --- For the template ---

    def _total(self, names):
        """Sum of the cells as they appear on the page; unreadable cells are skipped."""
        total = Decimal(0)
        for name in names:
            try:
                total += Decimal(str(sanitize_separators(self[name].value() or 0)))
            except InvalidOperation:
                pass
        return _tidy(total)

    def assessment_rows(self):
        """One row per LO. An LO score divides by the row's total."""
        rows = []
        for lo in self.outcomes:
            names = [f"a_{lo.pk}_{assessment.pk}" for assessment in self.assessments]
            rows.append({"outcome": lo, "cells": [self[name] for name in names], "total": self._total(names)})
        return rows

    def po_rows(self):
        return [
            {"outcome": lo, "cells": [self[f"p_{lo.pk}_{po.pk}"] for po in self.program_outcomes]}
            for lo in self.outcomes
        ]

    def po_totals(self):
        """One total per PO column. A PO score divides by the column's total."""
        return [self._total(f"p_{lo.pk}_{po.pk}" for lo in self.outcomes) for po in self.program_outcomes]

    def cell_errors(self):
        return [f"{self.fields[name].label}: {errors[0]}" for name, errors in self.errors.items()]

    # --- Saving ---

    @transaction.atomic
    def save(self):
        """Write the whole table or nothing. Only cells that changed are touched."""
        # Two saves of the same course wait for each other, so they cannot mix
        # their rows or both insert the same link. (SQLite locks the whole file.)
        Course.objects.select_for_update().get(pk=self.offering.course_id)
        _sync(
            self._assessment_mappings(), lambda m: (m.learning_outcome_id, m.assessment_id),
            {(lo.pk, a.pk): self.cleaned_data[f"a_{lo.pk}_{a.pk}"] for lo in self.outcomes for a in self.assessments},
            lambda key, weight: AssessmentMapping(learning_outcome_id=key[0], assessment_id=key[1], weight=weight),
        )
        _sync(
            self._po_mappings(), lambda m: (m.learning_outcome_id, m.program_outcome_id),
            {(lo.pk, po.pk): self.cleaned_data[f"p_{lo.pk}_{po.pk}"] for lo in self.outcomes for po in self.program_outcomes},
            lambda key, weight: LearningOutcomeMapping(
                learning_outcome_id=key[0], program_outcome_id=key[1], weight=weight
            ),
        )


def _sync(mappings, key_of, wanted, build):
    """Make the stored links equal to `wanted` ({key: weight or None/0})."""
    existing = {key_of(mapping): mapping for mapping in mappings}
    removed, changed, added = [], [], []
    for key, weight in wanted.items():
        mapping = existing.get(key)
        if not weight:
            if mapping:
                removed.append(mapping.pk)
        elif mapping is None:
            added.append(build(key, weight))
        elif mapping.weight != weight:
            mapping.weight = weight
            changed.append(mapping)
    objects = mappings.model.objects
    if removed:
        objects.filter(pk__in=removed).delete()
    if changed:
        objects.bulk_update(changed, ["weight"])
    if added:
        objects.bulk_create(added)


def setup_warnings(offering):
    """Links that are missing, in plain words. Without them grades do not reach the PO scores."""
    outcomes = list(offering.course.learning_outcomes.all())
    measured = set(AssessmentMapping.objects.filter(
        assessment__offering=offering).values_list("learning_outcome_id", flat=True))
    linked = set(LearningOutcomeMapping.objects.filter(
        learning_outcome__course=offering.course).values_list("learning_outcome_id", flat=True))
    warnings = []
    for lo in outcomes:
        if lo.pk not in measured:
            warnings.append(f"{lo.code} hiçbir değerlendirmeye bağlı değil, puanı hesaplanamaz.")
        if lo.pk not in linked:
            warnings.append(f"{lo.code} hiçbir PO'ya bağlı değil, program çıktılarına katkısı olmaz.")
    for assessment in offering.assessments.filter(lo_mappings__isnull=True):
        warnings.append(f"{assessment.name} hiçbir öğrenme çıktısına bağlı değil, notları puanlara katılmaz.")
    return warnings
