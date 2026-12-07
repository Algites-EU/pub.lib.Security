"""Compatibility adapter for historical and structured bootstrap version bounds."""
import re


def boundary_expression(value, key):
    """Return the canonical operator-prefix form, preserving inclusion."""
    if value is None:
        return None
    if isinstance(value, dict):
        if set(value) != {'Version', 'Inclusive'} or not isinstance(value['Version'], str) or not value['Version'] or type(value['Inclusive']) is not bool:
            raise ValueError(f'Invalid structured {key} boundary: {value!r}')
        return ('>' if key == 'Minimum' else '<') + ('=' if value['Inclusive'] else '') + value['Version']
    if not isinstance(value, str):
        raise ValueError(f'Invalid {key} boundary: {value!r}')
    # Normalize the suffix notation accepted by the historical schema.
    match = re.fullmatch(r'([^<>=!\s]+)(<=|>=|<|>)', value)
    if match:
        version, op = match.groups()
        return {'<': '>', '<=': '>=', '>': '<', '>=': '<='}[op] + version
    return value
