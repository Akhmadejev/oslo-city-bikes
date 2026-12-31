from datetime import date

import pytest

from bysykkel.holidays import easter_sunday, public_holidays


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (2008, date(2008, 3, 23)),
        (2019, date(2019, 4, 21)),
        (2024, date(2024, 3, 31)),
        (2025, date(2025, 4, 20)),
        (2026, date(2026, 4, 5)),
        (2038, date(2038, 4, 25)),
    ],
)
def test_easter_sunday(year, expected):
    assert easter_sunday(year) == expected


def test_public_holidays_2026():
    assert public_holidays(2026) == {
        date(2026, 1, 1): "New Year's Day",
        date(2026, 4, 2): "Maundy Thursday",
        date(2026, 4, 3): "Good Friday",
        date(2026, 4, 5): "Easter Sunday",
        date(2026, 4, 6): "Easter Monday",
        date(2026, 5, 1): "Labour Day",
        date(2026, 5, 14): "Ascension Day",
        date(2026, 5, 17): "Constitution Day",
        date(2026, 5, 24): "Whit Sunday",
        date(2026, 5, 25): "Whit Monday",
        date(2026, 12, 25): "Christmas Day",
        date(2026, 12, 26): "Second Day of Christmas",
    }


def test_ascension_day_on_a_fixed_holiday_is_listed_once():
    # In 2008 Ascension Day fell on 1 May.
    holidays = public_holidays(2008)
    assert len(holidays) == 11
    assert holidays[date(2008, 5, 1)] == "Labour Day"
