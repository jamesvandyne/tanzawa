import dataclasses
import logging

from django import http

from data.plugins import plugin
from data.plugins import pool as plugin_pool_module
from domain.wrapped import queries

logger = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True)
class CoreStats:
    total_posts: int
    posts_per_kind: dict[str, int]
    total_words: int
    busiest_month: queries.BusiestMonth | None
    longest_post: queries.LongestPost | None
    first_post: queries.PostSummary | None
    last_post: queries.PostSummary | None
    places: list[queries.Place]
    checkins: queries.CheckinTotals
    regular_venues: list[queries.VenueVisits]
    checkin_distance_km: float
    furthest_checkin: queries.FurthestCheckin | None
    favorite_weekday: queries.FavoriteWeekday | None
    checkin_map_points: list[queries.MapPoint]
    checkin_photos: list[queries.CheckinPhoto]
    checkin_photo_count: int
    trips: list[queries.TripSummary]
    photos: int

    @property
    def times_around_the_world(self) -> float:
        return self.checkin_distance_km / queries.EARTH_CIRCUMFERENCE_KM


@dataclasses.dataclass(frozen=True)
class YearInReview:
    year: int
    core: CoreStats
    sections: list[plugin.YearInReviewSection]

    @property
    def is_empty(self) -> bool:
        return self.core.total_posts == 0 and not self.sections


def _core_stats(year: int, user_id: int | None) -> CoreStats:
    checkin_photos, checkin_photo_count = queries.checkin_photos(year, user_id)
    return CoreStats(
        total_posts=queries.total_posts(year, user_id),
        posts_per_kind=queries.posts_per_kind(year, user_id),
        total_words=queries.total_words(year, user_id),
        busiest_month=queries.busiest_month(year, user_id),
        longest_post=queries.longest_post(year, user_id),
        first_post=queries.first_post(year, user_id),
        last_post=queries.last_post(year, user_id),
        places=queries.checkin_places(year, user_id),
        checkins=queries.checkin_totals(year, user_id),
        regular_venues=queries.regular_venues(year, user_id),
        checkin_distance_km=queries.checkin_distance_km(year, user_id),
        furthest_checkin=queries.furthest_checkin(year, user_id),
        favorite_weekday=queries.favorite_weekday(year, user_id),
        checkin_map_points=queries.checkin_map_points(year, user_id),
        checkin_photos=checkin_photos,
        checkin_photo_count=checkin_photo_count,
        trips=queries.trips(year, user_id),
        photos=queries.photo_count(year, user_id),
    )


def _plugin_sections(year: int, request: http.HttpRequest) -> list[plugin.YearInReviewSection]:
    sections = []
    for year_plugin in plugin_pool_module.plugin_pool.year_in_review_plugins():
        try:
            section = year_plugin.year_in_review_section(request, year)
        except Exception:
            # One broken plugin must not take the page down.
            logger.exception("Year in review section failed for plugin %s", year_plugin.identifier)
            continue
        if section is not None:
            sections.append(section)
    return sorted(sections, key=lambda section: section.order)


def build_year_in_review(year: int, user_id: int | None, request: http.HttpRequest) -> YearInReview:
    """
    Gather the core stats and every enabled plugin's section for the year.
    """
    return YearInReview(year=year, core=_core_stats(year, user_id), sections=_plugin_sections(year, request))
