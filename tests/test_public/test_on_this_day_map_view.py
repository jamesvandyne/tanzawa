import datetime

import pytest
from django.urls import reverse

from core.constants import Visibility
from tests import factories


def _checkin(name: str, dt_published: datetime.datetime, visibility=Visibility.PUBLIC):
    entry = factories.CheckinEntry(
        t_post__dt_published=dt_published,
        t_post__visibility=visibility,
    )
    entry.t_checkin.update_name_url(name, "https://example.test")
    return entry.t_post


@pytest.mark.django_db
class TestOnThisDayMap:
    @pytest.fixture(autouse=True)
    def frozen_now(self, time_machine):
        time_machine.move_to(datetime.datetime(2024, 11, 30, 12, 0, tzinfo=datetime.timezone.utc), tick=False)

    @pytest.fixture
    def target_url(self):
        return reverse("public:on_this_day_map")

    @pytest.fixture
    def checkins(self):
        utc = datetime.timezone.utc
        return [
            _checkin("Cafe 2019", datetime.datetime(2019, 11, 30, 12, 0, tzinfo=utc)),
            _checkin("Ramen 2022", datetime.datetime(2022, 11, 30, 12, 0, tzinfo=utc)),
            _checkin("Other Day", datetime.datetime(2022, 11, 29, 12, 0, tzinfo=utc)),
            _checkin("Secret Spot", datetime.datetime(2021, 11, 30, 12, 0, tzinfo=utc), Visibility.PRIVATE),
        ]

    def test_defaults_to_today_across_years(self, client, target_url, checkins):
        response = client.get(target_url)

        content = response.content.decode()
        assert response.status_code == 200
        assert "Cafe 2019" in content
        assert "Ramen 2022" in content
        assert "Other Day" not in content
        assert [y["year"] for y in response.context["years"]] == [2022, 2019]
        assert response.context["years"][0]["years_ago"] == 2

    def test_hides_private_checkins_from_anonymous(self, client, target_url, checkins):
        response = client.get(target_url)

        assert "Secret Spot" not in response.content.decode()

    def test_shows_own_private_checkins(self, client, target_url, checkins):
        client.force_login(checkins[3].p_author)

        response = client.get(target_url)

        assert "Secret Spot" in response.content.decode()

    def test_date_param(self, client, target_url, checkins):
        response = client.get(target_url, {"date": "11-29"})

        content = response.content.decode()
        assert "Other Day" in content
        assert "Cafe 2019" not in content

    @pytest.mark.parametrize("value", ["13-01", "02-30", "nope", ""])
    def test_invalid_date_falls_back_to_today(self, client, target_url, value):
        response = client.get(target_url, {"date": value})

        assert response.status_code == 200
        assert response.context["date_key"] == "11-30"

    @pytest.mark.parametrize(
        "date_key,previous_date,next_date",
        [("01-01", "12-31", "01-02"), ("12-31", "12-30", "01-01"), ("02-28", "02-27", "02-29")],
    )
    def test_prev_next_wrap(self, client, target_url, date_key, previous_date, next_date):
        response = client.get(target_url, {"date": date_key})

        assert response.context["previous_date"] == previous_date
        assert response.context["next_date"] == next_date

    def test_empty_day(self, client, target_url):
        response = client.get(target_url, {"date": "06-15"})

        assert response.status_code == 200
        assert "No checkins on June 15" in response.content.decode()

    def test_uses_local_day(self, client, target_url, settings):
        settings.TIME_ZONE = "Asia/Tokyo"
        # 20:00 UTC on Mar 1 is 05:00 on Mar 2 in Tokyo.
        _checkin("Late Night", datetime.datetime(2023, 3, 1, 20, 0, tzinfo=datetime.timezone.utc))

        assert "Late Night" in client.get(target_url, {"date": "03-02"}).content.decode()
        assert "Late Night" not in client.get(target_url, {"date": "03-01"}).content.decode()
