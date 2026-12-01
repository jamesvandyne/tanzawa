"""
Read-side queries for the Year in Review page.

Every stat counts only published posts the visitor can see, with ``dt_published`` inside the year in the site's
timezone. Anonymous visitors never see PRIVATE or UNLISTED posts counted.
"""

import collections
import dataclasses
import datetime

from django.db import models
from django.utils import html, timezone

from core import constants
from data.entry import models as entry_models
from data.files import models as file_models
from data.indieweb import constants as indieweb_constants
from data.post import models as post_models
from data.trips import models as trip_models
from domain.posts import queries as post_queries
from domain.settings import queries as settings_queries


@dataclasses.dataclass(frozen=True)
class PostSummary:
    title: str
    url: str
    dt_published: datetime.datetime


@dataclasses.dataclass(frozen=True)
class LongestPost:
    post: PostSummary
    words: int


@dataclasses.dataclass(frozen=True)
class BusiestMonth:
    month: datetime.date
    posts: int


@dataclasses.dataclass(frozen=True)
class Place:
    locality: str
    region: str
    country_name: str


@dataclasses.dataclass(frozen=True)
class TripSummary:
    name: str
    url: str
    d_start: datetime.date | None
    d_end: datetime.date | None


def _year_bounds(year: int) -> tuple[datetime.datetime, datetime.datetime]:
    """
    Return the [start, end) datetimes of the year in the site's timezone.
    """
    tz = timezone.get_default_timezone()
    return datetime.datetime(year, 1, 1, tzinfo=tz), datetime.datetime(year + 1, 1, 1, tzinfo=tz)


def _posts_for_year(year: int, user_id: int | None) -> models.QuerySet[post_models.TPost]:
    start, end = _year_bounds(year)
    return post_queries.get_visible_published_posts(user_id).filter(dt_published__gte=start, dt_published__lt=end)


def _summarize(post: post_models.TPost) -> PostSummary:
    assert post.dt_published is not None
    return PostSummary(title=post.post_title, url=post.get_absolute_url(), dt_published=post.dt_published)


def _count_words(e_content: str) -> int:
    # Pad tags with spaces so words in adjacent blocks (</h1><p>) are not joined.
    return len(html.strip_tags(e_content.replace("<", " <").replace(">", "> ")).split())


def total_posts(year: int, user_id: int | None) -> int:
    return _posts_for_year(year, user_id).count()


def posts_per_kind(year: int, user_id: int | None) -> dict[str, int]:
    """
    Return post counts keyed by post kind, most common first.
    """
    rows = (
        _posts_for_year(year, user_id)
        .values("m_post_kind__key")
        .annotate(total=models.Count("pk"))
        .order_by("-total", "m_post_kind__key")
    )
    return {row["m_post_kind__key"]: row["total"] for row in rows}


def total_words(year: int, user_id: int | None) -> int:
    contents = _posts_for_year(year, user_id).values_list("ref_t_entry__e_content", flat=True)
    return sum(_count_words(content or "") for content in contents)


def busiest_month(year: int, user_id: int | None) -> BusiestMonth | None:
    """
    Return the month with the most posts. Ties go to the earlier month.
    """
    tz = timezone.get_default_timezone()
    counts = collections.Counter(
        timezone.localtime(dt, tz).month for dt in _posts_for_year(year, user_id).values_list("dt_published", flat=True)
    )
    if not counts:
        return None
    month, posts = min(counts.items(), key=lambda item: (-item[1], item[0]))
    return BusiestMonth(month=datetime.date(year, month, 1), posts=posts)


def longest_post(year: int, user_id: int | None) -> LongestPost | None:
    longest: tuple[int, int] | None = None
    for pk, content in _posts_for_year(year, user_id).values_list("pk", "ref_t_entry__e_content"):
        words = _count_words(content or "")
        if longest is None or words > longest[1]:
            longest = (pk, words)
    if longest is None:
        return None
    post = post_models.TPost.objects.select_related("ref_t_entry", "m_post_kind").get(pk=longest[0])
    return LongestPost(post=_summarize(post), words=longest[1])


def _first_by(year: int, user_id: int | None, ordering: str) -> PostSummary | None:
    post = _posts_for_year(year, user_id).select_related("ref_t_entry", "m_post_kind").order_by(ordering, "pk").first()
    return _summarize(post) if post else None


def first_post(year: int, user_id: int | None) -> PostSummary | None:
    return _first_by(year, user_id, "dt_published")


def last_post(year: int, user_id: int | None) -> PostSummary | None:
    return _first_by(year, user_id, "-dt_published")


def checkin_places(year: int, user_id: int | None) -> list[Place]:
    """
    Return the distinct places checked in at during the year.
    """
    rows = (
        entry_models.TLocation.objects.filter(
            t_entry__t_post__in=_posts_for_year(year, user_id).filter(
                m_post_kind__key=indieweb_constants.MPostKinds.checkin
            )
        )
        .values_list("locality", "region", "country_name")
        .distinct()
        .order_by("country_name", "region", "locality")
    )
    return [Place(locality=locality, region=region, country_name=country) for locality, region, country in rows]


def trips(year: int, user_id: int | None) -> list[TripSummary]:
    """
    Return trips overlapping the year, earliest first.
    """
    first_day, last_day = datetime.date(year, 1, 1), datetime.date(year, 12, 31)
    qs = trip_models.TTrip.objects.visible_for_user(user_id).filter(
        d_start__lte=last_day,
    )
    qs = qs.filter(models.Q(d_end__gte=first_day) | models.Q(d_end__isnull=True, d_start__gte=first_day))
    if not user_id:
        qs = qs.exclude(visibility=constants.Visibility.UNLISTED)
    return [
        TripSummary(name=trip.name, url=trip.get_absolute_url(), d_start=trip.d_start, d_end=trip.d_end)
        for trip in qs.order_by("d_start", "pk")
    ]


def photo_count(year: int, user_id: int | None) -> int:
    return (
        file_models.TFile.objects.filter(posts__in=_posts_for_year(year, user_id), mime_type__startswith="image/")
        .distinct()
        .count()
    )


def is_year_public(year: int) -> bool:
    """
    Is the Year in Review for this year open to anonymous visitors?
    """
    return year <= settings_queries.get_site_settings().year_in_review_published_through
