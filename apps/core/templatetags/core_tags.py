"""
Custom template tags for core app.
"""
from django import template

register = template.Library()


@register.filter
def replace(value, args):
    """
    Replace occurrences of a substring with another substring.
    Usage: {{ value|replace:"old,new" }} or {{ value|replace:"old,new,count" }}

    Args can be:
    - "old,new" - replace all occurrences
    - "old,new,count" - replace up to count occurrences
    """
    if not isinstance(value, str):
        return value

    parts = args.split(',')
    if len(parts) < 2:
        return value

    old = parts[0]
    new = parts[1]
    count = int(parts[2]) if len(parts) > 2 else -1

    if count > 0:
        return value.replace(old, new, count)
    return value.replace(old, new)