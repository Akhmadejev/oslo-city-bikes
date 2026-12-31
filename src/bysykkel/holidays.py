"""Norwegian public holidays.

Rush hour traffic disappears on a public holiday, so these days must not be
counted as working days. The dates are worked out from the date of Easter, so
no calendar file has to be kept up to date.
"""

from __future__ import annotations

from datetime import date, timedelta


def easter_sunday(year: int) -> date:
    """Easter Sunday in the Gregorian calendar (the Meeus/Jones/Butcher method)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def public_holidays(year: int) -> dict[date, str]:
    """The public holidays of one year, by date.

    Ascension Day sometimes falls on 1 or 17 May. That date is then listed once.
    """
    easter = easter_sunday(year)
    movable = {
        -3: "Maundy Thursday",
        -2: "Good Friday",
        0: "Easter Sunday",
        1: "Easter Monday",
        39: "Ascension Day",
        49: "Whit Sunday",
        50: "Whit Monday",
    }
    holidays = {easter + timedelta(days=offset): name for offset, name in movable.items()}
    holidays.update(
        {
            date(year, 1, 1): "New Year's Day",
            date(year, 5, 1): "Labour Day",
            date(year, 5, 17): "Constitution Day",
            date(year, 12, 25): "Christmas Day",
            date(year, 12, 26): "Second Day of Christmas",
        }
    )
    return dict(sorted(holidays.items()))
