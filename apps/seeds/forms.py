from decimal import Decimal, ROUND_HALF_UP

from django import forms

from .models import SeedEntry, SeedImage, SeedRating
from .units import UNIT_CHOICES, format_quantity_unit, unit_label


def _format_quantity(quantity):
    return f'{quantity:f}'.rstrip('0').rstrip('.') or '0'


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        if not data:
            return []
        if not isinstance(data, (list, tuple)):
            data = [data]
        return [super().clean(image, initial) for image in data]


class SeedEntryForm(forms.ModelForm):
    MAX_IMAGES = 3
    MAX_IMAGE_SIZE = 5 * 1024 * 1024

    unit = forms.ChoiceField(
        choices=UNIT_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    upload_images = MultipleImageField(
        required=False,
        label='Seed photos',
        help_text='Upload up to 3 JPG, PNG, or WebP images, up to 5 MB each.',
    )
    remove_images = forms.ModelMultipleChoiceField(
        queryset=SeedImage.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label='Remove current photos',
    )

    class Meta:
        model = SeedEntry
        fields = [
            'name',
            'kind',
            'offer_type',
            'per_unit_price',
            'trade_for',
            'variety',
            'description',
            'quantity',
            'unit',
            'location',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'kind': forms.Select(attrs={'class': 'form-select'}),
            'offer_type': forms.Select(attrs={
                'class': 'form-select',
                'data-offer-type': '',
            }),
            'per_unit_price': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0.000000000001',
                'step': '0.000000000001',
                'data-offer-price': '',
            }),
            'trade_for': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'data-offer-trade': '',
            }),
            'variety': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0.001',
                'step': '0.001',
            }),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
        }
        labels = {
            'offer_type': 'How are you offering these seeds?',
            'per_unit_price': 'Price per unit (in your local currency)',
            'trade_for': 'What would you like in exchange?',
        }
        help_texts = {
            'per_unit_price': 'Price for each unit in the quantity field, such as 50 per kg.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._original_quantity = self.instance.quantity if self.instance.pk else None
        self._original_unit_price = self.instance.unit_price if self.instance.pk else None
        if self.instance.pk:
            self.fields['remove_images'].queryset = self.instance.images.all()
            known_units = {
                value
                for _, group_choices in UNIT_CHOICES
                for value, _ in group_choices
            }
            if self.instance.unit not in known_units:
                self.fields['unit'].choices = [
                    *self.fields['unit'].choices,
                    ('Current unit (legacy)', [
                        (self.instance.unit, f'Keep current unit: {self.instance.unit}'),
                    ]),
                ]
        self.fields['upload_images'].widget.attrs.update({
            'class': 'form-control',
            'accept': '.jpg,.jpeg,.png,.webp',
        })
        if (
            self.instance.pk
            and self.instance.per_unit_price is None
            and self.instance.price is not None
            and self.instance.quantity
        ):
            self.initial['per_unit_price'] = self.instance.unit_price

    def clean(self):
        cleaned_data = super().clean()
        kind = cleaned_data.get('kind')
        offer_type = cleaned_data.get('offer_type')
        upload_images = cleaned_data.get('upload_images', [])
        remove_images = cleaned_data.get('remove_images', [])

        for image in upload_images:
            if image.size > self.MAX_IMAGE_SIZE:
                self.add_error('upload_images', f'Each image must be 5 MB or smaller: {image.name}')

        current_image_count = self.instance.images.count() if self.instance.pk else 0
        remaining_image_count = current_image_count - len(remove_images)
        if remaining_image_count + len(upload_images) > self.MAX_IMAGES:
            self.add_error(
                'upload_images',
                f'A post can have up to {self.MAX_IMAGES} photos. Remove a current photo or select fewer images.',
            )

        if kind != SeedEntry.Kind.HAVE:
            cleaned_data['offer_type'] = ''
            cleaned_data['per_unit_price'] = None
            cleaned_data['trade_for'] = ''
            return cleaned_data

        if not offer_type:
            self.add_error('offer_type', 'Choose sale, free, or trade for a seed you have.')
        elif offer_type == SeedEntry.OfferType.SALE:
            per_unit_price = cleaned_data.get('per_unit_price')
            quantity = cleaned_data.get('quantity')
            if per_unit_price is None:
                self.add_error('per_unit_price', 'Enter a price per unit for seeds offered for sale.')
            elif quantity is not None:
                listing_total = (per_unit_price * quantity).quantize(
                    Decimal('0.01'),
                    rounding=ROUND_HALF_UP,
                )
                if listing_total < Decimal('0.01'):
                    self.add_error('per_unit_price', 'The total listed price must be at least 0.01.')
                elif listing_total > Decimal('99999999.99'):
                    self.add_error('per_unit_price', 'The total listed price cannot exceed 99,999,999.99.')
            cleaned_data['trade_for'] = ''
        elif offer_type == SeedEntry.OfferType.FREE:
            cleaned_data['per_unit_price'] = None
            cleaned_data['trade_for'] = ''
        elif offer_type == SeedEntry.OfferType.TRADE:
            cleaned_data['per_unit_price'] = None
            if not cleaned_data.get('trade_for', '').strip():
                self.add_error('trade_for', 'Describe what you would like in exchange.')
        return cleaned_data

    def save(self, commit=True):
        entry = super().save(commit=False)
        if entry.offer_type == SeedEntry.OfferType.SALE and entry.per_unit_price is not None:
            if (
                not entry.pk
                or entry.quantity != self._original_quantity
                or entry.per_unit_price != self._original_unit_price
            ):
                entry.price = entry.price_for_quantity(entry.quantity)
        else:
            entry.price = None
        if commit:
            entry.save()
            self.save_m2m()
        return entry

    def save_images(self, entry):
        for image in self.cleaned_data['remove_images']:
            image.delete()
        for image in self.cleaned_data['upload_images']:
            SeedImage.objects.create(entry=entry, image=image)


class SeedOrderForm(forms.Form):
    quantity = forms.DecimalField(
        max_digits=13,
        decimal_places=3,
        min_value=Decimal('0.001'),
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': '0.001',
            'step': '0.001',
        }),
    )
    delivery_address = forms.CharField(
        max_length=1000,
        strip=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
        }),
    )

    def __init__(self, *args, entry, available_quantity, **kwargs):
        super().__init__(*args, **kwargs)
        self.entry = entry
        self.available_quantity = available_quantity
        self.fields['quantity'].widget.attrs['max'] = available_quantity
        self.fields['quantity'].label = f'Quantity ({unit_label(entry.unit)})'

    def clean_quantity(self):
        quantity = self.cleaned_data['quantity']
        if quantity > self.available_quantity:
            raise forms.ValidationError(
                f'Only {_format_quantity(self.available_quantity)} '
                f'{format_quantity_unit(self.available_quantity, self.entry.unit)} are currently available.'
            )
        if self.entry.price_for_quantity(quantity) < Decimal('0.01'):
            raise forms.ValidationError(
                'Choose a larger quantity so the total is at least 0.01.'
            )
        return quantity

    def clean_delivery_address(self):
        address = self.cleaned_data['delivery_address'].strip()
        if not address:
            raise forms.ValidationError('Enter a delivery address.')
        return address


class SeedTradeRequestForm(forms.Form):
    quantity = forms.DecimalField(
        max_digits=13,
        decimal_places=3,
        min_value=Decimal('0.001'),
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': '0.001',
            'step': '0.001',
        }),
    )
    offer_description = forms.CharField(
        max_length=1000,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Describe the seeds or items you can offer in exchange.',
        }),
    )

    def __init__(self, *args, entry, available_quantity, **kwargs):
        super().__init__(*args, **kwargs)
        self.entry = entry
        self.available_quantity = available_quantity
        self.fields['quantity'].widget.attrs['max'] = available_quantity
        self.fields['quantity'].label = f'Quantity ({unit_label(entry.unit)})'

    def clean_quantity(self):
        quantity = self.cleaned_data['quantity']
        if quantity > self.available_quantity:
            raise forms.ValidationError(
                f'Only {_format_quantity(self.available_quantity)} '
                f'{format_quantity_unit(self.available_quantity, self.entry.unit)} are currently available.'
            )
        return quantity

    def clean_offer_description(self):
        description = self.cleaned_data['offer_description'].strip()
        if not description:
            raise forms.ValidationError('Describe what you are offering in exchange.')
        return description


class SeedRatingForm(forms.ModelForm):
    score = forms.ChoiceField(
        choices=[(value, f'{value} star{"s" if value != 1 else ""}') for value in range(1, 6)],
        widget=forms.RadioSelect,
        label='Your rating',
    )

    class Meta:
        model = SeedRating
        fields = ['score']
