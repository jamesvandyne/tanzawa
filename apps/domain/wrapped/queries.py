"""
Read-side queries for the Year in Review page.

Every stat counts only published posts the visitor can see, with ``dt_published`` inside the year in the site's
timezone. Anonymous visitors never see PRIVATE or UNLISTED posts counted.
"""

import calendar
import collections
import dataclasses
import datetime
import math
import uuid

from django.db import models
from django.utils import html, timezone

from core import constants
from data.entry import models as entry_models
from data.files import models as file_models
from data.indieweb import constants as indieweb_constants
from data.post import models as post_models
from data.trips import models as trip_models
from data.wrapped import models as wrapped_models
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


EARTH_RADIUS_KM = 6371.0
EARTH_CIRCUMFERENCE_KM = 40075.0
# The home page features last year's Year in Review from January 1 through this (month, day).
FEATURED_UNTIL = (1, 31)
# Below this, the furthest check-in is just across town and not worth a card.
FURTHEST_MIN_KM = 50.0


@dataclasses.dataclass(frozen=True)
class CheckinTotals:
    checkins: int
    venues: int
    new_venues: int
    cities: int
    countries: int


@dataclasses.dataclass(frozen=True)
class VenueVisits:
    name: str
    locality: str
    visits: int
    # The most recent photo taken at the venue that year.
    photo: uuid.UUID | None = None


@dataclasses.dataclass(frozen=True)
class StartPoint:
    name: str
    lon: float
    lat: float


@dataclasses.dataclass(frozen=True)
class FurthestCheckin:
    name: str
    place: str
    start: StartPoint
    km: float
    lon: float
    lat: float
    # (lat, lon) pairs along the great circle from the start, as a plane would fly.
    arc: list[tuple[float, float]]
    photo: uuid.UUID | None = None


@dataclasses.dataclass(frozen=True)
class FavoriteWeekday:
    weekday: str
    checkins: int


@dataclasses.dataclass(frozen=True)
class _Checkin:
    post_id: int
    post_url: str
    name: str
    locality: str
    region: str
    country_name: str
    lon: float
    lat: float
    dt_published: datetime.datetime


def _checkins(posts: models.QuerySet[post_models.TPost]) -> list[_Checkin]:
    """
    Check-ins for the given posts, oldest first. Venues are identified by name, as on the maps page.
    """
    rows = (
        entry_models.TCheckin.objects.filter(
            t_entry__t_post__in=posts.filter(m_post_kind__key=indieweb_constants.MPostKinds.checkin)
        )
        .select_related("t_location", "t_entry__t_post")
        .order_by("t_entry__t_post__dt_published", "pk")
    )
    return [
        _Checkin(
            post_id=row.t_entry.t_post_id,
            post_url=row.t_entry.t_post.get_absolute_url(),
            name=row.name,
            locality=row.t_location.locality,
            region=row.t_location.region,
            country_name=row.t_location.country_name,
            # Points store longitude as x and latitude as y.
            lon=row.t_location.point.x,
            lat=row.t_location.point.y,
            dt_published=row.t_entry.t_post.dt_published,
        )
        for row in rows
    ]


def _photos_by_post(checkins: list[_Checkin]) -> dict[int, list[uuid.UUID]]:
    """
    Image uuids attached to each check-in's post, in the order they were added.
    """
    rows = (
        file_models.TFilePost.objects.filter(
            t_post_id__in=[checkin.post_id for checkin in checkins], t_file__mime_type__startswith="image/"
        )
        .order_by("pk")
        .values_list("t_post_id", "t_file__uuid")
    )
    photos: dict[int, list[uuid.UUID]] = collections.defaultdict(list)
    for post_id, file_uuid in rows:
        photos[post_id].append(file_uuid)
    return photos


def _latest_photo(checkins: list[_Checkin], photos: dict[int, list[uuid.UUID]]) -> uuid.UUID | None:
    for checkin in reversed(checkins):
        if photos.get(checkin.post_id):
            return photos[checkin.post_id][0]
    return None


def _haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    lon1, lat1, lon2, lat2 = map(math.radians, (lon1, lat1, lon2, lat2))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def checkin_totals(year: int, user_id: int | None) -> CheckinTotals:
    """
    Count the year's check-ins, venues, cities and countries. A venue is new when no earlier check-in has its name.
    """
    checkins = _checkins(_posts_for_year(year, user_id))
    venues = {checkin.name for checkin in checkins}
    start, _ = _year_bounds(year)
    earlier_venues = set(
        entry_models.TCheckin.objects.filter(
            t_entry__t_post__in=post_queries.get_visible_published_posts(user_id).filter(dt_published__lt=start)
        ).values_list("name", flat=True)
    )
    return CheckinTotals(
        checkins=len(checkins),
        venues=len(venues),
        new_venues=len(venues - earlier_venues),
        cities=len({(checkin.locality, checkin.country_name) for checkin in checkins if checkin.locality}),
        countries=len({checkin.country_name for checkin in checkins if checkin.country_name}),
    )


def regular_venues(year: int, user_id: int | None, limit: int = 3) -> list[VenueVisits]:
    """
    The most visited venues of the year, most visits first. Only venues visited more than once count.
    """
    checkins = _checkins(_posts_for_year(year, user_id))
    counts = collections.Counter((c.name, c.locality) for c in checkins)
    ranked = [item for item in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit] if item[1] > 1]
    photos = _photos_by_post(checkins)
    return [
        VenueVisits(
            name=name,
            locality=locality,
            visits=visits,
            photo=_latest_photo([c for c in checkins if (c.name, c.locality) == (name, locality)], photos),
        )
        for (name, locality), visits in ranked
    ]


def checkin_distance_km(year: int, user_id: int | None) -> float:
    """
    The distance between consecutive check-ins, added up: a lower bound on how far you went.
    """
    checkins = _checkins(_posts_for_year(year, user_id))
    return sum(_haversine_km(a.lon, a.lat, b.lon, b.lat) for a, b in zip(checkins, checkins[1:]))


def start_point(year: int) -> StartPoint:
    """
    Where the year's travels start, from its Year in Review settings. Years without settings use the defaults.
    """
    options = wrapped_models.MYearInReview.objects.filter(year=year).first() or wrapped_models.MYearInReview()
    return StartPoint(name=options.start_name, lon=options.start_longitude, lat=options.start_latitude)


def _to_vector(lon: float, lat: float) -> tuple[float, float, float]:
    lon, lat = math.radians(lon), math.radians(lat)
    return math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)


def great_circle_arc(start: StartPoint, lon: float, lat: float, steps: int = 64) -> list[tuple[float, float]]:
    """
    Points along the shortest path over the globe, as (lat, lon).

    Longitudes are unwrapped so the line crosses the antimeridian instead of jumping back across the map.
    """
    a, b = _to_vector(start.lon, start.lat), _to_vector(lon, lat)
    omega = math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b)))))
    if omega == 0:
        return [(start.lat, start.lon), (lat, lon)]
    points: list[tuple[float, float]] = []
    previous_lon = start.lon
    for step in range(steps + 1):
        t = step / steps
        wa, wb = math.sin((1 - t) * omega) / math.sin(omega), math.sin(t * omega) / math.sin(omega)
        x, y, z = (wa * p + wb * q for p, q in zip(a, b))
        point_lon = math.degrees(math.atan2(y, x))
        point_lon += 360 * round((previous_lon - point_lon) / 360)
        previous_lon = point_lon
        points.append((math.degrees(math.atan2(z, math.hypot(x, y))), point_lon))
    return points


def furthest_checkin(year: int, user_id: int | None) -> FurthestCheckin | None:
    """
    The check-in furthest from the year's start point.
    """
    checkins = _checkins(_posts_for_year(year, user_id))
    if not checkins:
        return None
    start = start_point(year)
    km, furthest = max(((_haversine_km(start.lon, start.lat, c.lon, c.lat), c) for c in checkins), key=lambda x: x[0])
    if km < FURTHEST_MIN_KM:
        return None
    place = ", ".join(filter(None, [furthest.locality or furthest.region, furthest.country_name]))
    return FurthestCheckin(
        name=furthest.name,
        place=place,
        start=start,
        km=km,
        lon=furthest.lon,
        lat=furthest.lat,
        arc=great_circle_arc(start, furthest.lon, furthest.lat),
        photo=_latest_photo([c for c in checkins if c.name == furthest.name], _photos_by_post(checkins)),
    )


@dataclasses.dataclass(frozen=True)
class MapPoint:
    name: str
    lat: float
    lon: float
    visits: int


def checkin_map_points(year: int, user_id: int | None) -> list[MapPoint]:
    """
    One point per venue checked in at during the year, at the average of its check-ins, most visited first.
    """
    by_venue: dict[str, list[_Checkin]] = collections.defaultdict(list)
    for checkin in _checkins(_posts_for_year(year, user_id)):
        by_venue[checkin.name].append(checkin)
    points = [
        MapPoint(
            name=name,
            lat=sum(c.lat for c in visits) / len(visits),
            lon=sum(c.lon for c in visits) / len(visits),
            visits=len(visits),
        )
        for name, visits in by_venue.items()
    ]
    return sorted(points, key=lambda point: (-point.visits, point.name))


@dataclasses.dataclass(frozen=True)
class CheckinPhoto:
    uuid: uuid.UUID
    post_url: str
    name: str
    dt_published: datetime.datetime


def checkin_photos(year: int, user_id: int | None, limit: int = 9) -> tuple[list[CheckinPhoto], int]:
    """
    Up to ``limit`` photos from the year's check-ins, spread evenly through the year, and how many there were.
    """
    checkins = _checkins(_posts_for_year(year, user_id))
    photos = _photos_by_post(checkins)
    every = [
        CheckinPhoto(uuid=file_uuid, post_url=c.post_url, name=c.name, dt_published=c.dt_published)
        for c in checkins
        for file_uuid in photos.get(c.post_id, [])
    ]
    if len(every) <= limit:
        return every, len(every)
    step = (len(every) - 1) / (limit - 1)
    return [every[round(i * step)] for i in range(limit)], len(every)


def favorite_weekday(year: int, user_id: int | None) -> FavoriteWeekday | None:
    """
    The day of the week with the most check-ins, in the site's timezone. Ties go to Monday-first order.
    """
    tz = timezone.get_default_timezone()
    counts = collections.Counter(
        timezone.localtime(c.dt_published, tz).weekday() for c in _checkins(_posts_for_year(year, user_id))
    )
    if not counts:
        return None
    weekday, checkins = min(counts.items(), key=lambda item: (-item[1], item[0]))
    return FavoriteWeekday(weekday=calendar.day_name[weekday], checkins=checkins)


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


def _public_years() -> range:
    """
    Return the years whose Year in Review is open to anonymous visitors.

    Without a last year, a year is published once it is over.
    """
    site_settings = settings_queries.get_site_settings()
    first = site_settings.year_in_review_published_from
    last = site_settings.year_in_review_published_through
    if not first and not last:
        return range(0)
    return range(first or datetime.MINYEAR, (last or timezone.localdate().year - 1) + 1)


def is_year_public(year: int) -> bool:
    """
    Is the Year in Review for this year open to anonymous visitors?
    """
    return year in _public_years()


def has_public_years() -> bool:
    """
    Is the Year in Review of any year open to anonymous visitors?
    """
    return bool(_public_years())


@dataclasses.dataclass(frozen=True)
class PublishedYear:
    year: int
    posts: int
    checkins: int


def _published_year(year: int, user_id: int | None) -> PublishedYear:
    return PublishedYear(
        year=year,
        posts=total_posts(year, user_id),
        checkins=len(_checkins(_posts_for_year(year, user_id))),
    )


def published_years(user_id: int | None) -> list[PublishedYear]:
    """
    List the published Years in Review that have posts the visitor can see, newest first.
    """
    public_years = _public_years()
    if not public_years:
        return []
    _, end = _year_bounds(public_years[-1])
    tz = timezone.get_default_timezone()
    years = (
        post_queries.get_visible_published_posts(user_id)
        .filter(dt_published__lt=end)
        .datetimes("dt_published", "year", order="DESC", tzinfo=tz)
    )
    return [_published_year(year.year, user_id) for year in years if year.year in public_years]


def featured_year(user_id: int | None) -> PublishedYear | None:
    """
    Return last year's Year in Review to feature on the home page, early in the new year.

    Only while it is published and has posts the visitor can see.
    """
    today = timezone.localdate()
    if (today.month, today.day) > FEATURED_UNTIL:
        return None
    year = today.year - 1
    if not is_year_public(year):
        return None
    featured = _published_year(year, user_id)
    return featured if featured.posts else None
