from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.validators import FileExtensionValidator
from .models import ConferenceRegistration

class RegistrationForm(forms.ModelForm):
    class Meta:
        model = ConferenceRegistration
        fields = ["full_name", "zone_congregation", "payment_status", "payment_method", "receipt"]
        widgets = {
            "full_name": forms.TextInput(attrs={"placeholder": "Enter your complete name", "autocomplete": "name"}),
            "zone_congregation": forms.TextInput(attrs={"placeholder": "Enter your zone or congregation"}),
        }

    def __init__(self, *args, day=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.day_value = day
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-control"})
        self.fields["receipt"].widget.attrs.update({"accept": ".jpg,.jpeg,.png,.pdf"})
        self.fields["receipt"].required = False

    def clean_receipt(self):
        receipt = self.cleaned_data.get("receipt")
        if receipt:
            if receipt.size > 5 * 1024 * 1024:
                raise forms.ValidationError("Receipt must be 5 MB or smaller.")
            ext = receipt.name.rsplit(".", 1)[-1].lower() if "." in receipt.name else ""
            if ext not in {"jpg", "jpeg", "png", "pdf"}:
                raise forms.ValidationError("Upload a JPG, PNG, or PDF file.")
        return receipt

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("payment_status")
        method = cleaned.get("payment_method")
        receipt = cleaned.get("receipt")
        if status == ConferenceRegistration.PaymentStatus.FULL and method == ConferenceRegistration.PaymentMethod.GCASH and not receipt:
            self.add_error("receipt", "Please upload your GCash receipt for fully paid GCash registrations.")

        name = cleaned.get("full_name")
        zone = cleaned.get("zone_congregation")
        if self.day_value and name and zone:
            existing = ConferenceRegistration.objects.filter(
                full_name=name, zone_congregation=zone, day=self.day_value
            )
            if self.instance.pk:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                self.add_error(
                    None,
                    "A registration with the same name and zone for this day already exists. "
                    "Please contact the organizers if you need help.",
                )
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.day = self.day_value
        if commit:
            instance.save()
        return instance


class IDUploadForm(forms.Form):
    spreadsheet = forms.FileField(
        label="Applicant spreadsheet",
        validators=[FileExtensionValidator(["xlsx", "xlsm", "csv"])],
        help_text=(
            "Upload .xlsx, .xlsm, or .csv with Full Name and Gmail/Email columns. "
            "The first name is used on the badge and as a new account username; "
            "accounts are created or updated with the password YA2026."
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["spreadsheet"].widget.attrs.update({"class": "form-control", "accept": ".xlsx,.xlsm,.csv"})

    def clean_spreadsheet(self):
        upload = self.cleaned_data["spreadsheet"]
        if upload.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Spreadsheet must be 5 MB or smaller.")
        return upload


class IDBadgeForm(forms.Form):
    """Add or edit a badge name. Badge text style is fixed for everyone."""

    name = forms.CharField(
        label="Name",
        max_length=180,
        widget=forms.TextInput(
            attrs={"placeholder": "Enter your complete name", "autocomplete": "name"}
        ),
        help_text="Only the first name is printed. Titles such as Ps. stay with the name.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].widget.attrs.update({"class": "form-control"})

    def clean_name(self):
        return self.cleaned_data["name"].strip()


class AccountCreateForm(forms.Form):
    """Create an attendee account with the shared conference password."""

    username = forms.CharField(
        label="Username",
        max_length=150,
        validators=[UnicodeUsernameValidator()],
        help_text="The attendee types this at login.",
    )
    full_name = forms.CharField(
        label="Full name",
        max_length=180,
        widget=forms.TextInput(
            attrs={"placeholder": "Enter your complete name", "autocomplete": "name"}
        ),
    )
    zone_congregation = forms.CharField(
        label="Zone / Congregation",
        max_length=180,
        widget=forms.TextInput(
            attrs={"placeholder": "Enter your zone or congregation"}
        ),
    )
    email = forms.EmailField(label="Email (optional)", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-control"})

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("That username is already taken.")
        return username

    def clean_full_name(self):
        return self.cleaned_data["full_name"].strip()

    def clean_zone_congregation(self):
        return self.cleaned_data["zone_congregation"].strip()


class AccountEditForm(forms.Form):
    """Edit an attendee account's login and profile details."""

    username = forms.CharField(
        label="Username",
        max_length=150,
        validators=[UnicodeUsernameValidator()],
        help_text="The attendee types this at login (not case-sensitive).",
    )
    first_name = forms.CharField(label="First name", max_length=150)
    full_name = forms.CharField(
        label="Full name",
        max_length=180,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    zone_congregation = forms.CharField(label="Zone / Congregation", max_length=180)
    email = forms.EmailField(label="Email (optional)", required=False)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-control"})

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        qs = get_user_model().objects.filter(username__iexact=username)
        if self.user is not None:
            qs = qs.exclude(pk=self.user.pk)
        if qs.exists():
            raise forms.ValidationError("That username is already taken.")
        return username

    def clean_first_name(self):
        return self.cleaned_data["first_name"].strip()

    def clean_full_name(self):
        return self.cleaned_data["full_name"].strip()

    def clean_zone_congregation(self):
        return self.cleaned_data["zone_congregation"].strip()


class ManualCertificateForm(forms.Form):
    """Render a certificate for a typed name without an attendee account."""

    full_name = forms.CharField(
        label="Full name",
        max_length=180,
        error_messages={"required": "Enter a name to print on the certificate."},
        widget=forms.TextInput(
            attrs={
                "placeholder": "Type the name printed on the certificate",
                "autocomplete": "off",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["full_name"].widget.attrs.update({"class": "form-control"})

    def clean_full_name(self):
        name = " ".join(self.cleaned_data["full_name"].split())
        if not name:
            raise forms.ValidationError("Enter a name to print on the certificate.")
        return name


class WalkInRegistrationForm(forms.Form):
    """Collect only the details needed to create a walk-in attendee account."""

    full_name = forms.CharField(
        label="Name",
        max_length=180,
        widget=forms.TextInput(
            attrs={"placeholder": "Enter your complete name", "autocomplete": "name"}
        ),
    )
    zone_congregation = forms.CharField(
        label="Zone / Congregation",
        max_length=180,
        widget=forms.TextInput(
            attrs={"placeholder": "Enter your zone or congregation"}
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-control"})

    def clean_full_name(self):
        return self.cleaned_data["full_name"].strip()

    def clean_zone_congregation(self):
        return self.cleaned_data["zone_congregation"].strip()
