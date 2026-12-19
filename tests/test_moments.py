"""The times of moments: repeats, zones, whole days, hidden moments and surprises."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

from custom_components.daymark.moments import between, current_or_next

NOW = datetime(2026, 12, 19, tzinfo=UTC)


def moment(local: str, zone: str = "Europe/Copenhagen", **more: Any) -> dict[str, Any]:
    """A made-up moment."""
    return {
        "id": "m1",
        "headline": "A day",
        "visible": True,
        "localDateTime": local,
        "timeZone": zone,
        **more,
    }


def starts(event: dict[str, Any], start: datetime, end: datetime) -> list[str]:
    """When it happens, as instants."""
    return [f"{o.starts_at:%Y-%m-%dT%H:%M}" for o in between([event], start, end, NOW)]


def test_one_time_in_its_own_zone_lasts_an_hour() -> None:
    [one] = between([moment("2027-07-01T18:30")], NOW, NOW + timedelta(days=365), NOW)
    assert one.start.isoformat() == "2027-07-01T18:30:00+02:00"
    assert one.ends_at - one.starts_at == timedelta(hours=1)


def test_midnight_is_a_whole_day() -> None:
    [one] = between([moment("2027-01-01T00:00")], NOW, NOW + timedelta(days=30), NOW)
    assert (one.start, one.end) == (date(2027, 1, 1), date(2027, 1, 2))


def test_yearly_keeps_its_wall_clock_time_and_counts_years() -> None:
    event = moment(
        "1990-07-20T09:00",
        headline="Signe turns {years}",
        eyebrow="{years} candles",
        repeat={"every": "year", "startYear": 1990},
    )
    found = between([event], NOW, NOW + timedelta(days=800), NOW)
    assert [o.summary for o in found] == ["Signe turns 37", "Signe turns 38"]
    assert found[0].description == "37 candles"
    assert found[0].starts_at.hour == 7
    assert len({o.uid for o in found}) == 2


def test_text_goes_without_years_when_nothing_counts_them() -> None:
    event = moment(
        "2027-01-20T09:00",
        headline="Ana turns {years}!",
        repeat={"every": "year", "startYear": 2028},
    )
    found = between([event], NOW, NOW + timedelta(days=800), NOW)
    assert [o.summary for o in found] == ["Ana turns!", "Ana turns 0!", "Ana turns 1!"]
    yearly = moment("2027-01-20T09:00", headline="{years}", repeat={"every": "year"})
    coming = current_or_next([yearly], NOW)
    assert coming and coming.summary == "A moment"


def test_a_day_the_month_lacks_falls_on_its_last() -> None:
    monthly = moment("2027-01-31T12:00", "UTC", repeat={"every": "month"})
    assert starts(monthly, NOW, datetime(2027, 5, 1, tzinfo=UTC)) == [
        "2027-01-31T12:00",
        "2027-02-28T12:00",
        "2027-03-31T12:00",
        "2027-04-30T12:00",
    ]
    leap = moment("2024-02-29T12:00", "UTC", repeat={"every": "year"})
    assert starts(leap, NOW, datetime(2028, 12, 1, tzinfo=UTC)) == [
        "2027-02-28T12:00",
        "2028-02-29T12:00",
    ]


def test_a_repeat_never_comes_before_its_first_time() -> None:
    event = moment("2030-06-01T12:00", "UTC", repeat={"every": "year"})
    assert starts(event, NOW, datetime(2030, 1, 1, tzinfo=UTC)) == []
    coming = current_or_next([event], NOW)
    assert coming and coming.starts_at.year == 2030


def test_daylight_saving_skips_forward_and_takes_the_first_of_two() -> None:
    year = datetime(2028, 1, 1, tzinfo=UTC)
    assert starts(moment("2027-03-28T02:30"), NOW, year) == ["2027-03-28T01:30"]
    assert starts(moment("2027-10-31T02:30"), NOW, year) == ["2027-10-31T00:30"]


def test_hidden_moments_and_surprises_stay_out() -> None:
    span = (NOW, NOW + timedelta(days=60))
    assert starts(moment("2027-01-01T12:00", visible=False), *span) == []
    reveal = {"localDateTime": "2026-12-24T18:00", "timeZone": "Europe/Copenhagen"}
    event = moment("2027-01-01T12:00", reveal=reveal)
    assert starts(event, *span) == []
    opened = datetime(2026, 12, 24, 17, tzinfo=UTC)
    assert between([event], *span, opened - timedelta(seconds=1)) == []
    assert len(between([event], *span, opened)) == 1


def test_current_until_its_hour_is_over() -> None:
    events = [moment("2026-12-19T12:00", "UTC"), moment("2026-12-20T12:00", "UTC", id="m2")]
    during = current_or_next(events, datetime(2026, 12, 19, 12, 59, tzinfo=UTC))
    after = current_or_next(events, datetime(2026, 12, 19, 13, tzinfo=UTC))
    assert during and during.uid == "m1"
    assert after and after.uid == "m2"
    assert current_or_next(events, datetime(2027, 1, 1, tzinfo=UTC)) is None


def test_the_end_of_time_ends() -> None:
    event = moment("2027-01-01T12:00", "UTC", repeat={"every": "year"})
    late = datetime(9999, 6, 1, tzinfo=UTC)
    assert between([event], late, datetime(9999, 12, 31, tzinfo=UTC), NOW) == []


def test_a_deck_may_drop_moments_once_their_day_is_over() -> None:
    events = [
        moment("2026-12-18T12:00"),
        moment("2020-12-18T12:00", id="m2", repeat={"every": "year"}),
    ]
    span = (NOW - timedelta(days=3), NOW)
    over = datetime(2026, 12, 18, 23, tzinfo=UTC)  # Midnight in Copenhagen.
    assert len(between(events, *span, over - timedelta(seconds=1), hide_past=True)) == 2
    assert [o.uid[:2] for o in between(events, *span, over, hide_past=True)] == ["m2"]
    assert len(between(events, *span, over)) == 2


def test_an_unknown_zone_costs_only_its_own_moment() -> None:
    events = [moment("2027-01-01T12:00", "Mars/Olympus"), moment("2027-01-02T12:00", id="m2")]
    coming = current_or_next(events, NOW)
    assert coming and coming.uid == "m2"
