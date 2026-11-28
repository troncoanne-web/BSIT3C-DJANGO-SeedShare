from decimal import Decimal


UNIT_CHOICES = [
    ('Packs / Packets', [
        ('pack', 'Pack'),
        ('packet', 'Packet'),
    ]),
    ('Grams / Kilograms', [
        ('g', 'Gram (g)'),
        ('kg', 'Kilogram (kg)'),
    ]),
    ('Pieces / Seeds', [
        ('piece', 'Piece'),
        ('seed', 'Single seed'),
        ('10 seeds', '10 seeds'),
    ]),
    ('Pounds / Ounces', [
        ('oz', 'Ounce (oz)'),
        ('lb', 'Pound (lb)'),
    ]),
    ('Containers', [
        ('tub', 'Tub'),
        ('jar', 'Jar'),
        ('bag', 'Bag'),
    ]),
]

_PLURALS = {
    'pack': 'packs',
    'packet': 'packets',
    'piece': 'pieces',
    'seed': 'seeds',
    '10 seeds': '10-seed sets',
    'tub': 'tubs',
    'jar': 'jars',
    'bag': 'bags',
}

_LEGACY_UNITS = {
    'seeds': 'seed',
    'packets': 'packet',
    'packs': 'pack',
    'grams': 'g',
    'kilograms': 'kg',
    'pieces': 'piece',
    'ounces': 'oz',
    'pounds': 'lb',
}


def normalize_legacy_unit(unit):
    return _LEGACY_UNITS.get(unit.strip().lower(), unit)


def unit_label(unit):
    return next(
        (
            label
            for _, choices in UNIT_CHOICES
            for value, label in choices
            if value == unit
        ),
        unit,
    )


def format_quantity_unit(quantity, unit):
    if Decimal(str(quantity)) == Decimal('1'):
        return unit
    return _PLURALS.get(unit, unit)
