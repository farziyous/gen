import re

PERSIAN_DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')


def normalize_phone(value):
    """Return the phone as 09xxxxxxxxx, or None if it isn't a valid Iranian mobile."""
    if not value:
        return None

    value = str(value).translate(PERSIAN_DIGITS)
    value = re.sub(r'[\s\-()]', '', value)

    if value.startswith('+98'):
        value = '0' + value[3:]
    elif value.startswith('0098'):
        value = '0' + value[4:]
    elif value.startswith('98') and len(value) == 12:
        value = '0' + value[2:]
    elif value.startswith('9') and len(value) == 10:
        value = '0' + value

    if re.fullmatch(r'09\d{9}', value):
        return value
    return None