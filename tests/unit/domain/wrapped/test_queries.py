import datetime
import zoneinfo

import pytest
from django.contrib.gis import geos

from core import constants
from domain.wrapped import queries

UTC = datetime.UTC


def _at(month: int, day: int = 15, year: int = 2025) -> datetime.datetime:
    return datetime.datetime(year, month, day, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def frozen_now(time_machine):
    time_machine.move_to(datetime.datetime(2026, 6, 1, tzinfo=UTC), tick=False)


@pytest.fixture
def author(factory):
    return factory.User()


@pytest.fixture
def note(factory, author):
    def make(dt_published, content="<p>one two three</p>", **post_kwargs):
        return factory.StatusEntry(
            e_content=content,
            t_post__p_author=author,
            t_post__dt_published=dt_published,
            **{f"t_post__{key}": value for key, value in post_kwargs.items()},
        ).t_post

    return make


@pytest.mark.django_db
class TestVisibility:
    def test_counts_only_published_public_posts_for_anonymous(self, note, factory, author):
        note(_at(3))
        note(_at(4), visibility=constants.Visibility.PRIVATE)
        note(_at(5), visibility=constants.Visibility.UNLISTED)
        factory.StatusEntry(t_post=factory.DraftNotePost(p_author=author, dt_published=_at(6)))

        assert queries.total_posts(2025, None) == 1

    def test_author_sees_private_and_unlisted_but_not_drafts(self, note, factory, author):
        note(_at(3))
        note(_at(4), visibility=constants.Visibility.PRIVATE)
        note(_at(5), visibility=constants.Visibility.UNLISTED)
        factory.StatusEntry(t_post=factory.DraftNotePost(p_author=author, dt_published=_at(6)))

        assert queries.total_posts(2025, author.pk) == 3

    def test_private_post_does_not_change_anonymous_word_count(self, note):
        note(_at(3), content="<p>one two</p>")
        note(_at(4), content="<p>secret secret secret</p>", visibility=constants.Visibility.PRIVATE)

        assert queries.total_words(2025, None) == 2


@pytest.mark.django_db
class TestYearBoundary:
    def test_uses_site_timezone(self, note, settings):
        settings.TIME_ZONE = "Asia/Tokyo"
        tokyo = zoneinfo.ZoneInfo("Asia/Tokyo")
        # 00:30 on 1 January in Tokyo is still 31 December in UTC.
        note(datetime.datetime(2026, 1, 1, 0, 30, tzinfo=tokyo))
        note(datetime.datetime(2025, 12, 31, 23, 30, tzinfo=tokyo))

        assert queries.total_posts(2025, None) == 1
        assert queries.total_posts(2026, None) == 1


@pytest.mark.django_db
class TestStats:
    def test_posts_per_kind(self, note, factory, author):
        note(_at(1))
        note(_at(2))
        factory.ArticleEntry(t_post__p_author=author, t_post__dt_published=_at(3))

        assert queries.posts_per_kind(2025, None) == {"note": 2, "article": 1}

    def test_total_words_strips_html(self, note):
        note(_at(1), content="<h1>Hello</h1><p>big <b>wide</b> world</p>")

        assert queries.total_words(2025, None) == 4

    def test_busiest_month(self, note):
        note(_at(2))
        note(_at(5, day=1))
        note(_at(5, day=2))

        assert queries.busiest_month(2025, None) == queries.BusiestMonth(month=datetime.date(2025, 5, 1), posts=2)

    def test_longest_post(self, note):
        note(_at(1), content="<p>short</p>")
        longest = note(_at(2), content="<p>this one is longer</p>")

        result = queries.longest_post(2025, None)

        assert result is not None
        assert result.words == 4
        assert result.post.url == longest.get_absolute_url()

    def test_first_and_last_post(self, note):
        first = note(_at(1))
        note(_at(6))
        last = note(_at(11))

        assert queries.first_post(2025, None).url == first.get_absolute_url()
        assert queries.last_post(2025, None).url == last.get_absolute_url()

    def test_checkin_places(self, factory, author):
        factory.CheckinEntry(t_post__p_author=author, t_post__dt_published=_at(1))
        factory.CheckinEntry(t_post__p_author=author, t_post__dt_published=_at(2))

        assert queries.checkin_places(2025, None) == [
            queries.Place(locality="Kawauchi", region="Fukushima+Prefecture", country_name="Japan")
        ]

    def test_trips_overlapping_year(self, factory, author):
        factory.Trip(
            name="Spanning", p_author=author, d_start=datetime.date(2024, 12, 28), d_end=datetime.date(2025, 1, 3)
        )
        factory.Trip(name="Inside", p_author=author, d_start=datetime.date(2025, 5, 1), d_end=datetime.date(2025, 5, 4))
        factory.Trip(name="Before", p_author=author, d_start=datetime.date(2024, 5, 1), d_end=datetime.date(2024, 5, 4))
        factory.Trip(
            name="Unlisted",
            p_author=author,
            d_start=datetime.date(2025, 7, 1),
            d_end=datetime.date(2025, 7, 2),
            visibility=constants.Visibility.UNLISTED,
        )

        assert [trip.name for trip in queries.trips(2025, None)] == ["Spanning", "Inside"]

    def test_photo_count(self, note, factory):
        post = note(_at(1))
        other = note(_at(2))
        factory.File(posts=[post, other])
        factory.File(posts=[post])
        factory.File(posts=[post], mime_type="application/pdf", filename="doc.pdf")

        assert queries.photo_count(2025, None) == 2

    def test_empty_year(self):
        assert queries.total_posts(2025, None) == 0
        assert queries.busiest_month(2025, None) is None
        assert queries.longest_post(2025, None) is None
        assert queries.first_post(2025, None) is None


TOKYO = (139.6917, 35.6895)
OSAKA = (135.5023, 34.6937)
LISBON = (-9.1393, 38.7223)


@pytest.fixture
def checkin(factory, author):
    def make(dt_published, name, locality, country_name="Japan", lon_lat=TOKYO, **post_kwargs):
        entry = factory.CheckinEntry(
            t_post__p_author=author,
            t_post__dt_published=dt_published,
            **{f"t_post__{key}": value for key, value in post_kwargs.items()},
        )
        entry.t_checkin.name = name
        entry.t_checkin.save()
        location = entry.t_checkin.t_location
        location.locality = locality
        location.region = ""
        location.country_name = country_name
        location.point = geos.Point(*lon_lat)
        location.save()
        return entry.t_post

    return make


@pytest.mark.django_db
class TestCheckinStats:
    def test_totals_count_new_venues_against_earlier_years(self, checkin):
        checkin(_at(5, year=2024), "Blue Bottle", "Tokyo")
        checkin(_at(1), "Blue Bottle", "Tokyo")
        checkin(_at(2), "Blue Bottle", "Tokyo")
        checkin(_at(3), "Okonomiyaki Kiji", "Osaka", lon_lat=OSAKA)
        checkin(_at(4), "Cafe Lisboa", "Lisbon", "Portugal", lon_lat=LISBON)

        assert queries.checkin_totals(2025, None) == queries.CheckinTotals(
            checkins=4, venues=3, new_venues=2, cities=3, countries=2
        )

    def test_private_checkins_hidden_from_anonymous(self, checkin, author):
        checkin(_at(1), "Blue Bottle", "Tokyo")
        checkin(_at(2), "Secret Spot", "Tokyo", visibility=constants.Visibility.PRIVATE)

        assert queries.checkin_totals(2025, None).checkins == 1
        assert queries.checkin_totals(2025, author.pk).checkins == 2

    def test_regular_venues_need_repeat_visits(self, checkin):
        for month in (1, 2, 3):
            checkin(_at(month), "Blue Bottle", "Tokyo")
        checkin(_at(4), "Kissa", "Tokyo")
        checkin(_at(5), "Kissa", "Tokyo")
        checkin(_at(6), "Once Only", "Tokyo")

        assert queries.regular_venues(2025, None) == [
            queries.VenueVisits(name="Blue Bottle", locality="Tokyo", visits=3),
            queries.VenueVisits(name="Kissa", locality="Tokyo", visits=2),
        ]

    def test_distance_adds_up_consecutive_checkins(self, checkin):
        checkin(_at(1), "A", "Tokyo")
        checkin(_at(2), "B", "Osaka", lon_lat=OSAKA)
        checkin(_at(3), "C", "Tokyo")

        # Tokyo to Osaka is about 397 km as the crow flies; there and back again.
        assert queries.checkin_distance_km(2025, None) == pytest.approx(794, abs=5)

    def test_furthest_from_haneda_by_default(self, checkin):
        checkin(_at(1), "A", "Tokyo")
        checkin(_at(2), "C", "Osaka", lon_lat=OSAKA)
        checkin(_at(3), "Cafe Lisboa", "Lisbon", "Portugal", lon_lat=LISBON)

        furthest = queries.furthest_checkin(2025, None)

        assert furthest is not None
        assert furthest.name == "Cafe Lisboa"
        assert furthest.place == "Lisbon, Portugal"
        assert furthest.start.name == "Haneda Airport"
        assert furthest.km == pytest.approx(11_170, rel=0.01)
        assert furthest.arc[0] == pytest.approx((35.5494, 139.7798))
        assert furthest.arc[-1] == pytest.approx((LISBON[1], LISBON[0]))

    def test_furthest_from_the_years_start_point(self, checkin, factory):
        factory.YearInReview(year=2025, start_name="Lisbon Airport", start_latitude=38.7742, start_longitude=-9.1342)
        checkin(_at(1), "Cafe Lisboa", "Lisbon", "Portugal", lon_lat=LISBON)
        checkin(_at(2), "C", "Osaka", lon_lat=OSAKA)

        furthest = queries.furthest_checkin(2025, None)

        assert furthest is not None
        assert furthest.name == "C"
        assert furthest.start.name == "Lisbon Airport"

    def test_no_furthest_when_staying_near_the_start(self, checkin):
        checkin(_at(1), "A", "Tokyo")
        checkin(_at(2), "B", "Tokyo")

        assert queries.furthest_checkin(2025, None) is None

    def test_arc_crosses_the_antimeridian_without_jumping(self):
        haneda = queries.StartPoint(name="Haneda", lon=139.7798, lat=35.5494)

        arc = queries.great_circle_arc(haneda, -118.4085, 33.9416)

        longitudes = [lon for _, lon in arc]
        assert all(b > a for a, b in zip(longitudes, longitudes[1:]))
        assert longitudes[-1] == pytest.approx(360 - 118.4085)
        # A plane flies north of the straight line on the map.
        assert max(lat for lat, _ in arc) > 45

    def test_map_points_one_per_venue(self, checkin):
        checkin(_at(1), "Blue Bottle", "Tokyo", lon_lat=(139.0, 35.0))
        checkin(_at(2), "Blue Bottle", "Tokyo", lon_lat=(139.2, 35.2))
        checkin(_at(3), "Cafe Lisboa", "Lisbon", "Portugal", lon_lat=LISBON)

        assert queries.checkin_map_points(2025, None) == [
            queries.MapPoint(name="Blue Bottle", lat=pytest.approx(35.1), lon=pytest.approx(139.1), visits=2),
            queries.MapPoint(name="Cafe Lisboa", lat=LISBON[1], lon=LISBON[0], visits=1),
        ]

    def test_checkin_photos_spread_through_the_year(self, checkin, factory):
        files = []
        for month in range(1, 13):
            post = checkin(_at(month), f"Cafe {month}", "Tokyo")
            files.append(factory.File(posts=[post]))
        note_post = factory.StatusEntry(t_post__dt_published=_at(6)).t_post
        factory.File(posts=[note_post])

        photos, total = queries.checkin_photos(2025, None, limit=4)

        assert total == 12
        assert [photo.uuid for photo in photos] == [files[i].uuid for i in (0, 4, 7, 11)]
        assert photos[0].name == "Cafe 1"

    def test_private_checkin_photos_hidden_from_anonymous(self, checkin, factory):
        factory.File(posts=[checkin(_at(1), "Secret", "Tokyo", visibility=constants.Visibility.PRIVATE)])

        assert queries.checkin_photos(2025, None) == ([], 0)

    def test_regular_and_furthest_get_latest_photo(self, checkin, factory):
        checkin(_at(1), "Blue Bottle", "Tokyo")
        first = factory.File(posts=[checkin(_at(2), "Blue Bottle", "Tokyo")])
        latest = factory.File(posts=[checkin(_at(3), "Blue Bottle", "Tokyo")])
        lisbon = factory.File(posts=[checkin(_at(4), "Cafe Lisboa", "Lisbon", "Portugal", lon_lat=LISBON)])

        assert first.uuid != latest.uuid
        assert queries.regular_venues(2025, None)[0].photo == latest.uuid
        assert queries.furthest_checkin(2025, None).photo == lisbon.uuid

    def test_favorite_weekday(self, checkin):
        # 2025-03-01 and 2025-03-08 are Saturdays; 2025-03-03 is a Monday.
        checkin(_at(3, day=1), "A", "Tokyo")
        checkin(_at(3, day=8), "B", "Tokyo")
        checkin(_at(3, day=3), "C", "Tokyo")

        assert queries.favorite_weekday(2025, None) == queries.FavoriteWeekday(weekday="Saturday", checkins=2)

    def test_empty_year(self):
        assert queries.checkin_totals(2025, None).checkins == 0
        assert queries.regular_venues(2025, None) == []
        assert queries.checkin_distance_km(2025, None) == 0
        assert queries.furthest_checkin(2025, None) is None
        assert queries.favorite_weekday(2025, None) is None


@pytest.mark.django_db
class TestPublishedYears:
    def test_nothing_published(self, note):
        note(_at(3))

        assert queries.published_years(None) == []

    def test_lists_published_years_with_posts_newest_first(self, note, factory):
        factory.Settings(year_in_review_published_through=2025)
        note(_at(3, year=2023))
        note(_at(3))
        note(_at(4))
        note(_at(3, year=2026))

        assert queries.published_years(None) == [
            queries.PublishedYear(year=2025, posts=2, checkins=0),
            queries.PublishedYear(year=2023, posts=1, checkins=0),
        ]

    def test_starts_from_first_year_and_skips_unfinished_years(self, note, factory):
        factory.Settings(year_in_review_published_from=2024)
        for year in (2023, 2024, 2025, 2026):
            note(_at(3, year=year))

        assert [year.year for year in queries.published_years(None)] == [2025, 2024]

    def test_first_year_uses_site_timezone(self, note, factory, settings):
        settings.TIME_ZONE = "Asia/Tokyo"
        factory.Settings(year_in_review_published_from=2025)
        # 2025-01-01 in Tokyo.
        note(datetime.datetime(2024, 12, 31, 16, tzinfo=UTC))

        assert [year.year for year in queries.published_years(None)] == [2025]

    def test_skips_years_with_only_hidden_posts(self, note, factory):
        factory.Settings(year_in_review_published_through=2025)
        note(_at(3, year=2024), visibility=constants.Visibility.PRIVATE)
        note(_at(3))

        assert [year.year for year in queries.published_years(None)] == [2025]

    def test_uses_site_timezone(self, note, factory, settings):
        settings.TIME_ZONE = "Asia/Tokyo"
        factory.Settings(year_in_review_published_through=2024)
        # 2025-01-01 in Tokyo, which is not yet published.
        note(datetime.datetime(2024, 12, 31, 16, tzinfo=UTC))

        assert queries.published_years(None) == []


@pytest.mark.django_db
class TestIsYearPublic:
    @pytest.mark.parametrize(
        "first, last, public",
        [
            (0, 0, []),
            (0, 2024, [2023, 2024]),
            (2024, 0, [2024, 2025]),
            (2024, 2024, [2024]),
            # An explicit last year publishes a year before it ends.
            (2026, 2026, [2026]),
            # Nothing is public until the first year ends.
            (2026, 0, []),
        ],
    )
    def test_range(self, factory, first, last, public):
        factory.Settings(year_in_review_published_from=first, year_in_review_published_through=last)

        assert [year for year in range(2023, 2028) if queries.is_year_public(year)] == public
        assert queries.has_public_years() is bool(public)

    def test_later_years_are_published_once_they_end(self, factory, time_machine):
        factory.Settings(year_in_review_published_from=2026)

        time_machine.move_to(datetime.datetime(2027, 1, 1, 12, tzinfo=UTC), tick=False)
        assert [year for year in range(2025, 2029) if queries.is_year_public(year)] == [2026]

        time_machine.move_to(datetime.datetime(2028, 1, 1, 12, tzinfo=UTC), tick=False)
        assert [year for year in range(2025, 2029) if queries.is_year_public(year)] == [2026, 2027]


@pytest.mark.django_db
class TestFeaturedYear:
    @pytest.fixture
    def published(self, note, factory):
        factory.Settings(year_in_review_published_through=2025)
        note(_at(3))

    @pytest.mark.parametrize("day", [datetime.datetime(2026, 1, 1, 0, 30), datetime.datetime(2026, 1, 31, 23, 30)])
    def test_featured_through_january(self, published, time_machine, day):
        time_machine.move_to(day.replace(tzinfo=UTC), tick=False)

        assert queries.featured_year(None) == queries.PublishedYear(year=2025, posts=1, checkins=0)

    def test_not_featured_after_january(self, published, time_machine):
        time_machine.move_to(datetime.datetime(2026, 2, 1, 0, 30, tzinfo=UTC), tick=False)

        assert queries.featured_year(None) is None

    def test_not_featured_until_published(self, note, factory, time_machine):
        factory.Settings(year_in_review_published_through=2024)
        note(_at(3))
        time_machine.move_to(datetime.datetime(2026, 1, 10, tzinfo=UTC), tick=False)

        assert queries.featured_year(None) is None

    def test_not_featured_without_visible_posts(self, note, factory, time_machine):
        factory.Settings(year_in_review_published_through=2025)
        note(_at(3), visibility=constants.Visibility.PRIVATE)
        time_machine.move_to(datetime.datetime(2026, 1, 10, tzinfo=UTC), tick=False)

        assert queries.featured_year(None) is None

    def test_uses_site_timezone(self, published, time_machine, settings):
        settings.TIME_ZONE = "Asia/Tokyo"
        # Still January 31 in UTC, but February 1 in Tokyo.
        time_machine.move_to(datetime.datetime(2026, 1, 31, 16, tzinfo=UTC), tick=False)

        assert queries.featured_year(None) is None
