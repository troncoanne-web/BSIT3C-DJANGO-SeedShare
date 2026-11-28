from django import template

from apps.seeds.units import format_quantity_unit

register = template.Library()


@register.filter
def unit_for_quantity(unit, quantity):
    return format_quantity_unit(quantity, unit)
