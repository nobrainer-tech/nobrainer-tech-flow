import pytest

from dates import parse


def test_plain_date():
    assert parse("2026-02-28") == (2026, 2, 28)


def test_leap_day():
    assert parse("2028-02-29") == (2028, 2, 29)


def test_month_13():
    with pytest.raises(ValueError):
        parse("2026-13-01")


def test_day_zero():
    with pytest.raises(ValueError):
        parse("2026-01-00")


def test_feb_30():
    with pytest.raises(ValueError):
        parse("2026-02-30")
