"""Ages, for the rules on young workers."""


def age_on(birth, d):
    """Completed years on ``d``.  The age goes up on the birthday itself."""
    years = d.year - birth.year
    if (d.month, d.day) < (birth.month, birth.day):
        years -= 1
    return years


def is_minor(birth, d, adult_age=18):
    if birth is None:
        return False
    return age_on(birth, d) < adult_age
