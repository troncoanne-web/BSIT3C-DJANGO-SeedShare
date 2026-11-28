from decimal import Decimal, ROUND_HALF_UP

import django.core.validators
from django.db import migrations, models


def backfill_per_unit_prices(apps, schema_editor):
    SeedEntry = apps.get_model('seeds', 'SeedEntry')
    for entry in SeedEntry.objects.exclude(price__isnull=True).iterator():
        if entry.quantity:
            entry.per_unit_price = (
                entry.price / Decimal(entry.quantity)
            ).quantize(Decimal('0.000000000001'), rounding=ROUND_HALF_UP)
            entry.save(update_fields=['per_unit_price'])


class Migration(migrations.Migration):

    dependencies = [
        ('seeds', '0007_seedrating_seed_rating_score_1_to_5'),
    ]

    operations = [
        migrations.AlterField(
            model_name='seedentry',
            name='quantity',
            field=models.DecimalField(
                decimal_places=3,
                default=1,
                max_digits=13,
                validators=[django.core.validators.MinValueValidator(Decimal('0.001'))],
            ),
        ),
        migrations.AlterField(
            model_name='seedorder',
            name='quantity',
            field=models.DecimalField(
                decimal_places=3,
                max_digits=13,
                validators=[django.core.validators.MinValueValidator(Decimal('0.001'))],
            ),
        ),
        migrations.AlterField(
            model_name='seedtraderequest',
            name='quantity',
            field=models.DecimalField(
                decimal_places=3,
                max_digits=13,
                validators=[django.core.validators.MinValueValidator(Decimal('0.001'))],
            ),
        ),
        migrations.AddField(
            model_name='seedentry',
            name='per_unit_price',
            field=models.DecimalField(
                blank=True,
                decimal_places=12,
                max_digits=20,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(Decimal('0.000000000001')),
                ],
            ),
        ),
        migrations.RunPython(backfill_per_unit_prices, migrations.RunPython.noop),
    ]
