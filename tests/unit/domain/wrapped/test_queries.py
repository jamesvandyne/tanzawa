import datetime
import zoneinfo

import pytest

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
