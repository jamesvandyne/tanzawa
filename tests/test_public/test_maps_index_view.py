import datetime

import pytest
from django.urls import reverse

from core.constants import Visibility
from domain.posts import queries as post_queries
from tests import factories

UTC = datetime.timezone.utc


@pytest.mark.django_db
class TestMapsIndex:
    def test_links_to_each_map(self, client):
        response = client.get(reverse("public:maps"))

        content = response.content.decode()
        assert response.status_code == 200
        assert reverse("public:on_this_day_map") in content
        assert reverse("public:cluster_map") in content

    def test_nav_points_to_maps_index(self, client):
        response = client.get(reverse("public:cluster_map"))

        assert f'href="{reverse("public:maps")}"' in response.content.decode()


def _checkin(name: str, dt_published: datetime.datetime, country: str = "Japan", visibility=Visibility.PUBLIC):
    entry = factories.CheckinEntry(t_post__dt_published=dt_published, t_post__visibility=visibility)
    entry.t_checkin.update_name_url(name, "https://example.test")
    entry.t_location.country_name = country
    entry.t_location.save()
    return entry.t_post


@pytest.mark.django_db
class TestMapsIndexStats:
    @pytest.fixture(autouse=True)
    def frozen_now(self, time_machine):
        time_machine.move_to(datetime.datetime(2024, 11, 30, 12, 0, tzinfo=UTC), tick=False)

    @pytest.fixture
    def checkins(self):
        return [
            _checkin("Cafe", datetime.datetime(2019, 3, 1, 12, 0, tzinfo=UTC)),
            _checkin("Cafe", datetime.datetime(2020, 3, 1, 12, 0, tzinfo=UTC)),
            _checkin("Diner", datetime.datetime(2022, 7, 4, 12, 0, tzinfo=UTC), country="USA"),
            _checkin("Somewhere", datetime.datetime(2023, 5, 5, 12, 0, tzinfo=UTC), country=""),
            _checkin("Hidden", datetime.datetime(2024, 1, 2, 12, 0, tzinfo=UTC), visibility=Visibility.UNLISTED),
        ]

    def test_stats_query(self, checkins):
        stats = post_queries.get_checkin_stats(None)

        assert stats.checkins == 4
        assert stats.places == 3  # "Cafe" twice counts once
        assert stats.countries == 2  # a blank country isn't counted
        assert stats.first_checkin_at == datetime.datetime(2019, 3, 1, 12, 0, tzinfo=UTC)
        assert stats.last_checkin_at == datetime.datetime(2023, 5, 5, 12, 0, tzinfo=UTC)

    def test_owner_sees_unlisted_in_stats(self, checkins):
        stats = post_queries.get_checkin_stats(checkins[4].p_author)

        assert stats.checkins == 5
        assert stats.last_checkin_at == datetime.datetime(2024, 1, 2, 12, 0, tzinfo=UTC)

    def test_page_shows_last_checkin_and_stats(self, client, checkins):
        content = client.get(reverse("public:maps")).content.decode()

        assert "Last checkin: May 5, 2023" in content
        assert "By the Numbers" in content
        assert "Since 2019" in content
        assert "4 checkins" in content
        assert "3 places" in content
        assert "2 countries" in content

    def test_page_without_checkins(self, client):
        content = client.get(reverse("public:maps")).content.decode()

        assert "Last checkin" not in content
        assert "By the Numbers" not in content
