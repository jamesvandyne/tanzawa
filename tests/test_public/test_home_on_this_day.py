import datetime
from unittest import mock

import pytest
from django.urls import reverse

from core.constants import Visibility
from domain.posts import queries as post_queries
from tests import factories

UTC = datetime.timezone.utc


def _checkin(name: str, dt_published: datetime.datetime, visibility=Visibility.PUBLIC):
    entry = factories.CheckinEntry(t_post__dt_published=dt_published, t_post__visibility=visibility)
    entry.t_checkin.update_name_url(name, "https://example.test")
    return entry.t_post


@pytest.fixture(autouse=True)
def frozen_now(time_machine):
    time_machine.move_to(datetime.datetime(2024, 11, 30, 12, 0, tzinfo=UTC), tick=False)


@pytest.mark.django_db
class TestOnThisDayHighlights:
    def test_first_checkin_per_past_year_newest_first(self):
        _checkin("Cafe 2019", datetime.datetime(2019, 11, 30, 9, 0, tzinfo=UTC))
        _checkin("Lunch 2019", datetime.datetime(2019, 11, 30, 12, 0, tzinfo=UTC))
        _checkin("Ramen 2022", datetime.datetime(2022, 11, 30, 12, 0, tzinfo=UTC))
        _checkin("Today", datetime.datetime(2024, 11, 30, 9, 0, tzinfo=UTC))
        _checkin("Other Day", datetime.datetime(2023, 11, 29, 12, 0, tzinfo=UTC))

        highlights = post_queries.get_on_this_day_highlights(None, today=datetime.date(2024, 11, 30))

        assert [p.ref_t_entry.t_checkin.name for p in highlights] == ["Ramen 2022", "Cafe 2019"]

    def test_limit(self):
        for year in range(2015, 2020):
            _checkin(f"Spot {year}", datetime.datetime(year, 11, 30, 12, 0, tzinfo=UTC))

        highlights = post_queries.get_on_this_day_highlights(None, today=datetime.date(2024, 11, 30), limit=3)

        assert [p.ref_t_entry.t_checkin.name for p in highlights] == ["Spot 2019", "Spot 2018", "Spot 2017"]

    def test_hides_private_from_anonymous(self):
        _checkin("Secret Spot", datetime.datetime(2021, 11, 30, 12, 0, tzinfo=UTC), Visibility.PRIVATE)

        assert post_queries.get_on_this_day_highlights(None, today=datetime.date(2024, 11, 30)) == []


@pytest.mark.django_db
class TestHomeOnThisDayCard:
    def test_shows_card(self, client, m_post_kinds):
        _checkin("Ramen 2022", datetime.datetime(2022, 11, 30, 12, 0, tzinfo=UTC))

        content = client.get(reverse("public:home")).content.decode()

        assert "On this day" in content
        assert "Ramen 2022" in content
        assert reverse("public:on_this_day_map") in content

    def test_hides_card_without_checkins(self, client, m_post_kinds):
        content = client.get(reverse("public:home")).content.decode()

        assert "On this day" not in content

    def test_shows_with_solar_generation(self, client, m_post_kinds, settings):
        settings.SUNBOTTLE_API_URL = "https://solar.example.test/"
        _checkin("Ramen 2022", datetime.datetime(2022, 11, 30, 12, 0, tzinfo=UTC))
        generation = {"today_generation": 12, "total_generation": 3456}

        with mock.patch("interfaces.public.home.views.sunbotte_queries.get_generation", return_value=generation):
            content = client.get(reverse("public:home")).content.decode()

        assert "On this day" in content
        assert "Solar Generation" in content
        assert "3,456 kWh total" in content

    def test_solar_generation_without_on_this_day(self, client, m_post_kinds, settings):
        settings.SUNBOTTLE_API_URL = "https://solar.example.test/"
        generation = {"today_generation": 12, "total_generation": 3456}

        with mock.patch("interfaces.public.home.views.sunbotte_queries.get_generation", return_value=generation):
            content = client.get(reverse("public:home")).content.decode()

        assert "On this day" not in content
        assert "Solar Generation" in content
