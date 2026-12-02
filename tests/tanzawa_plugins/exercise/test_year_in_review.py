import datetime

import pytest
from django.contrib.gis import geos
from django.test import RequestFactory
from model_bakery import baker

from tanzawa_plugin.exercise import plugin
from tanzawa_plugin.exercise.data.exercise import constants

UTC = datetime.UTC


def _make_activity(started_at: datetime.datetime, distance: float, elapsed_time: int, name: str = "Morning Run"):
    point = geos.Point(139.0, 35.0, srid=3857)
    return baker.make(
        "exercise.Activity",
        name=name,
        activity_type=constants.ActivityTypeChoices.run,
        started_at=started_at,
        distance=distance,
        elapsed_time=elapsed_time,
        start_point=point,
        end_point=point,
    )


def _section(year: int):
    return plugin.get_plugin().year_in_review_section(RequestFactory().get("/"), year)


@pytest.mark.django_db
class TestExerciseYearInReview:
    def test_section_for_year_with_activities(self):
        _make_activity(datetime.datetime(2025, 3, 1, tzinfo=UTC), distance=5000, elapsed_time=1800)
        _make_activity(datetime.datetime(2025, 6, 1, tzinfo=UTC), distance=21100, elapsed_time=7200, name="Half")
        _make_activity(datetime.datetime(2024, 6, 1, tzinfo=UTC), distance=42200, elapsed_time=14400)

        section = _section(2025)

        assert section is not None
        assert section.title == "Exercise"
        stats = {stat.label: stat for stat in section.stats}
        assert stats["Activities"].value == "2"
        assert stats["Kilometers"].value == "26.1"
        assert stats["Hours"].value == "2.5"
        assert stats["Longest"].value == "21.1 km"
        assert stats["Longest"].detail == "Half, June 1"
        assert "Kilometers per month" in section.html

    def test_none_for_year_without_activities(self):
        _make_activity(datetime.datetime(2024, 6, 1, tzinfo=UTC), distance=5000, elapsed_time=1800)

        assert _section(2025) is None

    def test_activity_at_new_year_is_in_the_new_year(self):
        _make_activity(datetime.datetime(2026, 1, 1, 0, 0, tzinfo=UTC), distance=5000, elapsed_time=1800)

        assert _section(2025) is None
        assert _section(2026) is not None

    def test_plugin_has_year_in_review(self):
        assert plugin.get_plugin().has_year_in_review is True
