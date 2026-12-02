import datetime
from unittest import mock

import pytest

from application.wrapped import year_in_review
from data.plugins import plugin


def _plugin(identifier: str, section=None, error: Exception | None = None):
    year_plugin = mock.Mock(identifier=identifier)
    if error:
        year_plugin.year_in_review_section.side_effect = error
    else:
        year_plugin.year_in_review_section.return_value = section
    return year_plugin


@pytest.fixture(autouse=True)
def frozen_now(time_machine):
    time_machine.move_to(datetime.datetime(2026, 6, 1, tzinfo=datetime.UTC), tick=False)


@pytest.fixture
def year_in_review_plugins():
    with mock.patch(
        "application.wrapped.year_in_review.plugin_pool_module.plugin_pool.year_in_review_plugins"
    ) as patched:
        yield patched


@pytest.mark.django_db
class TestBuildYearInReview:
    def test_collects_core_stats(self, factory, rf, year_in_review_plugins):
        year_in_review_plugins.return_value = []
        factory.StatusEntry(t_post__dt_published=datetime.datetime(2025, 3, 1, tzinfo=datetime.UTC))

        result = year_in_review.build_year_in_review(2025, None, rf.get("/"))

        assert result.core.total_posts == 1
        assert result.sections == []
        assert not result.is_empty

    def test_sorts_plugin_sections_by_order(self, rf, year_in_review_plugins):
        later = plugin.YearInReviewSection(title="Later", order=20)
        sooner = plugin.YearInReviewSection(title="Sooner", order=10)
        year_in_review_plugins.return_value = [_plugin("a", later), _plugin("b", sooner)]

        result = year_in_review.build_year_in_review(2025, None, rf.get("/"))

        assert [section.title for section in result.sections] == ["Sooner", "Later"]

    def test_skips_plugins_returning_none(self, rf, year_in_review_plugins):
        year_in_review_plugins.return_value = [_plugin("a", None)]

        result = year_in_review.build_year_in_review(2025, None, rf.get("/"))

        assert result.sections == []
        assert result.is_empty

    def test_skips_plugins_that_raise(self, rf, year_in_review_plugins, caplog):
        section = plugin.YearInReviewSection(title="Works")
        year_in_review_plugins.return_value = [_plugin("broken", error=ValueError("boom")), _plugin("ok", section)]

        result = year_in_review.build_year_in_review(2025, None, rf.get("/"))

        assert result.sections == [section]
        assert "broken" in caplog.text
