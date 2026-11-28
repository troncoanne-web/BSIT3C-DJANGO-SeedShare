from django import forms
from django.contrib.auth import get_user_model

from .models import Message


class NewConversationForm(forms.Form):
    recipient = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'off',
            'placeholder': 'Enter username',
        }),
        label='Username',
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_recipient(self):
        username = self.cleaned_data['recipient'].strip()
        recipient = get_user_model().objects.filter(
            username=username,
            is_active=True,
        ).first()
        if recipient is None:
            raise forms.ValidationError('No active member has that username.')
        if recipient.pk == self.user.pk:
            raise forms.ValidationError('You cannot start a conversation with yourself.')
        return recipient


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ['content']
        widgets = {
            'content': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'maxlength': 2000,
                'placeholder': 'Write a message...',
            }),
        }
        labels = {'content': 'Message'}

    def clean_content(self):
        content = self.cleaned_data['content'].strip()
        if not content:
            raise forms.ValidationError('Write a message before sending.')
        return content
