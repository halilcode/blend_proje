from django import forms
from django.db.models import Max
from django.template.defaultfilters import floatformat

from grading.models import Assessment

from .models import LearningOutcome


class LearningOutcomeForm(forms.ModelForm):
    class Meta:
        model = LearningOutcome
        fields = ["number", "description"]
        labels = {"number": "Numara", "description": "Açıklama"}
        help_texts = {"description": "Öğrenci bu dersi bitirince ne yapabilecek? İzlencedeki metni yazın."}
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    # `course` is not a form field, so Django skips the unique (course, number)
    # check; without this the database would answer with a server error.
    def clean_number(self):
        number = self.cleaned_data["number"]
        same = LearningOutcome.objects.filter(course=self.instance.course, number=number)
        if same.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f"Bu derste LO{number} zaten var.")
        return number


class AssessmentForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ["name", "kind", "max_score", "date"]
        labels = {"name": "Ad", "kind": "Tür", "max_score": "En yüksek puan", "date": "Tarih (isteğe bağlı)"}
        localized_fields = ["max_score"]  # accepts "12,5"
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean_name(self):
        name = self.cleaned_data["name"]
        same = Assessment.objects.filter(offering=self.instance.offering, name=name)
        if same.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Bu derste bu adla bir değerlendirme var.")
        return name

    def clean_max_score(self):
        max_score = self.cleaned_data["max_score"]
        if self.instance.pk:
            highest = self.instance.grades.aggregate(highest=Max("score"))["highest"]
            if highest is not None and max_score < highest:
                raise forms.ValidationError(
                    f"Girilmiş en yüksek not {floatformat(highest, -2)}. En yüksek puan bunun altına inemez."
                )
        return max_score
