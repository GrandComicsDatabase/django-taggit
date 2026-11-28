from django import forms
from django.utils.translation import gettext as _

from taggit.utils import edit_string_for_tags, parse_tags


class TagWidgetMixin:
    def format_value(self, value):
        if value is not None and not isinstance(value, str):
            value = edit_string_for_tags(value)
        return super().format_value(value)


class TagWidget(TagWidgetMixin, forms.TextInput):
    pass


class TextareaTagWidget(TagWidgetMixin, forms.Textarea):
    pass


class TagField(forms.CharField):
    widget = TagWidget

    def clean(self, value):
        value = super().clean(value)
        try:
            return parse_tags(value)
        except ValueError:
            raise forms.ValidationError(
                _("Please provide a comma-separated list of tags.")
            )

    def has_changed(self, initial_value, data_value):
        # Always return False if the field is disabled since self.bound_data
        # always uses the initial value in this case.
        if self.disabled:
            return False

        try:
            data_value = self.clean(data_value)
        except forms.ValidationError:
            pass

        # normalize "empty values"
        if not data_value:
            data_value = []
        if not initial_value:
            initial_value = []

        initial_value = [tag.name for tag in initial_value]
        initial_value.sort()

        return initial_value != data_value


class MergeTagChoiceField(forms.ModelChoiceField):
    """A choice of tag that shows its slug, as names can repeat."""

    def label_from_instance(self, obj):
        """Name and slug: the slug is unique, the name is not."""
        return f"{obj.name} ({obj.slug})"


class MergeTagsForm(forms.Form):
    """The tag, by id, that the other selected tags are merged into."""

    target_tag = MergeTagChoiceField(
        label="Merge into",
        queryset=None,
        widget=forms.RadioSelect,
        help_text="Choose one of the selected tags",
    )

    def __init__(self, *args, tags, **kwargs):
        """Offer only the tags in ``tags``, the selected ones."""
        super().__init__(*args, **kwargs)
        self.fields["target_tag"].queryset = tags
