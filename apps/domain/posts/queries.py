import dataclasses
import datetime
import uuid as uuid_lib

from django.contrib.auth import models as auth_models
from django.contrib.gis import geos
from django.db.models import Count, Max, Min, Q, QuerySet
from django.utils import timezone

from core.constants import Visibility
from data.entry import models as entry_models
from data.indieweb.constants import MPostKinds, MPostStatuses
from data.post import models as post_models
from data.streams import models as stream_models


def _live_posts(user_id: int | None) -> QuerySet[post_models.TPost]:
    """
    Published posts whose publish date has arrived, limited to those the user may see.
    """
    return post_models.TPost.objects.visible_for_user(user_id=user_id) & post_models.TPost.objects.published()


def get_public_posts_for_user(
    user: auth_models.User | None,
    stream: stream_models.MStream | None = None,
    kinds: list[MPostKinds] | None = None,
):
    """
    This function gets all visible posts for a user sorted in reverse chronological order.
    """
    user_id = user.id if user else None
    posts = _live_posts(user_id)
    if stream:
        posts = posts.filter(streams=stream)
    if kinds:
        posts = posts.filter(m_post_kind__key__in=kinds)
    return (
        posts.exclude(visibility=Visibility.UNLISTED)
        .select_related("ref_t_entry")
        .prefetch_related(
            "ref_t_entry",
            "ref_t_entry__t_reply",
            "ref_t_entry__t_location",
            "ref_t_entry__t_checkin",
        )
        .all()
        .order_by("-dt_published")
    )


def get_visible_published_posts(user_id: int | None) -> QuerySet[post_models.TPost]:
    """
    Live posts the user may see. Unlisted posts are hidden from anonymous visitors only.

    Unlike get_public_posts_for_user, a logged-in author still sees their unlisted posts.
    """
    posts = _live_posts(user_id)
    if not user_id:
        posts = posts.exclude(visibility=Visibility.UNLISTED)
    return posts


def get_listed_entries(user_id: int | None) -> QuerySet[entry_models.TEntry]:
    """
    Entries of live posts that belong in public listings: never unlisted, never dated in the future.
    """
    return (
        entry_models.TEntry.objects.visible_for_user(user_id)
        .filter(t_post__in=post_models.TPost.objects.published())
        .exclude(t_post__visibility=Visibility.UNLISTED)
    )


def get_permalink_posts(user_id: int | None) -> QuerySet[post_models.TPost]:
    """
    Posts the user may open by permalink: live posts, plus their own published posts dated in the future.
    """
    posts = _live_posts(user_id)
    if user_id:
        posts |= post_models.TPost.objects.visible_for_user(user_id=user_id).filter(
            m_post_status__key=MPostStatuses.published, p_author_id=user_id
        )
    return posts


def get_last_post_with_location(
    user: auth_models.User | None,
    stream: stream_models.MStream | None = None,
    kinds: list[MPostKinds] | None = None,
) -> post_models.TPost | None:
    """
    Return the latest post with a location.
    """
    return get_public_posts_for_user(user, stream, kinds).filter(ref_t_entry__t_location__isnull=False).first()


def is_published(post_id: int) -> bool:
    """
    Return if the post is published.
    """
    return (
        post_models.TPost.objects.filter(id=post_id).values_list("m_post_status__key", flat=True).first()
        == MPostStatuses.published
    )


def determine_published_at(post: post_models.TPost, occurred_at: datetime.datetime) -> datetime.datetime | None:
    if post.m_post_status.key == post_models.MPostStatuses.published:
        if post.dt_published is None or not is_published(post.id):
            return occurred_at
    return None


def get_checkins_on_day(
    user: auth_models.User | auth_models.AnonymousUser | None, month: int, day: int
) -> QuerySet[post_models.TPost]:
    """
    Get every published checkin from the given month/day across all years, oldest first.

    Month/day lookups run in the current timezone (settings.TIME_ZONE), so late-night
    checkins land on the local day rather than the UTC one.
    """
    return (
        _visible_checkins(user)
        .filter(dt_published__month=month, dt_published__day=day)
        .select_related("ref_t_entry__t_checkin", "ref_t_entry__t_location")
        .order_by("dt_published")
    )


@dataclasses.dataclass(frozen=True)
class ClusterMapCheckin:
    uuid: uuid_lib.UUID
    name: str | None
    point: geos.Point | None


def get_cluster_map_checkins(user: auth_models.User | auth_models.AnonymousUser | None) -> list[ClusterMapCheckin]:
    """
    Get the uuid, venue name and point of every published checkin the user may see.
    """
    user_id = user.id if user and user.is_authenticated else None
    rows = (
        get_visible_published_posts(user_id)
        .filter(m_post_kind__key=MPostKinds.checkin)
        .values_list("uuid", "ref_t_entry__t_checkin__name", "ref_t_entry__t_location__point")
    )
    return [ClusterMapCheckin(uuid=post_uuid, name=name, point=point) for post_uuid, name, point in rows]


def _visible_checkins(user: auth_models.User | auth_models.AnonymousUser | None) -> QuerySet[post_models.TPost]:
    """
    Published checkins with a location that the user may see. Unlisted ones are hidden from anonymous visitors.
    """
    user_id = user.id if user and user.is_authenticated else None
    return get_visible_published_posts(user_id).filter(
        m_post_kind__key=MPostKinds.checkin,
        ref_t_entry__t_location__isnull=False,
    )


@dataclasses.dataclass(frozen=True)
class CheckinStats:
    checkins: int
    places: int
    countries: int
    first_checkin_at: datetime.datetime | None
    last_checkin_at: datetime.datetime | None


def get_checkin_stats(user: auth_models.User | auth_models.AnonymousUser | None) -> CheckinStats:
    """
    Totals across every checkin the user may see. Places are counted by venue name.
    """
    totals = _visible_checkins(user).aggregate(
        checkins=Count("id"),
        places=Count("ref_t_entry__t_checkin__name", distinct=True),
        countries=Count(
            "ref_t_entry__t_location__country_name",
            distinct=True,
            filter=~Q(ref_t_entry__t_location__country_name=""),
        ),
        first_checkin_at=Min("dt_published"),
        last_checkin_at=Max("dt_published"),
    )
    return CheckinStats(**totals)


def get_on_this_day_highlights(
    user: auth_models.User | auth_models.AnonymousUser | None, today: datetime.date, limit: int = 3
) -> list[post_models.TPost]:
    """
    Get the first checkin from each past year on today's month/day, newest year first.
    """
    first_per_year: dict[int, post_models.TPost] = {}
    for t_post in get_checkins_on_day(user, month=today.month, day=today.day).filter(dt_published__year__lt=today.year):
        first_per_year.setdefault(timezone.localtime(t_post.dt_published).year, t_post)
    return [first_per_year[year] for year in sorted(first_per_year, reverse=True)[:limit]]
