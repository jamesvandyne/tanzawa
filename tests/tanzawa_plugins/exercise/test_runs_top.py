import datetime

import pytest
from django.contrib.gis import geos
from django.test import RequestFactory
from django.utils import timezone
from model_bakery import baker

from tanzawa_plugin.exercise.data.exercise import constants
from tanzawa_plugin.exercise.interfaces.public import _runs


def _make_run(started_at: datetime.datetime, distance: float, elapsed_time: int):
    point = geos.Point(139.0, 35.0, srid=3857)
    activity = baker.make(
        "exercise.Activity",
        activity_type=constants.ActivityTypeChoices.run,
        started_at=started_at,
        distance=distance,
        elapsed_time=elapsed_time,
        start_point=point,
        end_point=point,
    )
    baker.make("exercise.Map", activity=activity, vendor_id=activity.vendor_id, svg='<svg class="h-size"></svg>')
    return activity


def _context():
    view = _runs.RunsTop()
    view.setup(RequestFactory().get("/runs/"))
    # Only the per-year data is under test; skip OG image lookup.
    view._get_meta = lambda: None
    return view.get_context_data()


@pytest.mark.django_db
class TestRunsTop:
    def test_groups_runs_by_year(self):
        _make_run(timezone.make_aware(datetime.datetime(2024, 3, 1)), distance=5000, elapsed_time=1800)
        _make_run(timezone.make_aware(datetime.datetime(2024, 6, 1)), distance=10000, elapsed_time=3600)
        _make_run(timezone.make_aware(datetime.datetime(2023, 1, 1)), distance=21000, elapsed_time=7200)

        by_year = {row["year"]: row for row in _context()["object_list"]}

        assert by_year[2024]["number_of_runs"] == 2
        assert by_year[2024]["total_kms"] == 15
        assert by_year[2024]["total_time"] == 1.5
        assert len(by_year[2024]["activities"]) == 2
        assert by_year[2023]["number_of_runs"] == 1
        assert by_year[2022]["number_of_runs"] == 0
        assert by_year[2022]["total_kms"] == 0

    def test_query_count_does_not_scale_with_years(self, django_assert_num_queries):
        for year in range(2015, 2025):
            _make_run(timezone.make_aware(datetime.datetime(year, 5, 1)), distance=5000, elapsed_time=1800)

        with django_assert_num_queries(1):
            _context()
