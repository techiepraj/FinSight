from decimal import Decimal, InvalidOperation

MAX_AMOUNT = Decimal("9999999999.99")


def parse_money(raw, allow_zero=False):
    """Returns (Decimal, None) or (None, error message)."""
    try:
        value = Decimal(str(raw).strip())
        if not value.is_finite():
            raise InvalidOperation
    except InvalidOperation:
        return None, "Enter a valid amount."
    if value < 0:
        return None, "Amount cannot be negative."
    if value == 0 and not allow_zero:
        return None, "Amount must be greater than zero."
    if value > MAX_AMOUNT:
        return None, "Amount is too large."
    if value.as_tuple().exponent < -2:
        return None, "Use at most 2 decimal places."
    return value, None


def parse_period(month, year):
    """Returns (month, year) as ints, or None if invalid."""
    try:
        m, y = int(month), int(year)
    except (TypeError, ValueError):
        return None
    if 1 <= m <= 12 and 2000 <= y <= 2100:
        return m, y
    return None