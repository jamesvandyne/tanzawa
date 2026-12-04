from collections.abc import Iterable

from django.contrib.gis.geos import Point
from django.db.models import F, QuerySet

from core import constants
from data.entry import models as entry_models
from data.post import models as post_models
from data.trips import models as trip_models
from domain.posts import queries as post_queries


def get_public_trips_for_user(user_id: int | None):
    """
    Get all publicly visible trips for a user.
    """
    return (
        trip_models.TTrip.objects.visible_for_user(user_id)
        .exclude(visibility=constants.Visibility.UNLISTED)
        .prefetch_related("t_trip_location")
        .order_by("-d_start")
    )


def get_visible_posts_for_trip(t_trip: trip_models.TTrip, user_id: int | None) -> QuerySet[post_models.TPost]:
    """
    Get the published posts in a trip that the user may see, oldest first.
    """
    return (
        post_queries.get_visible_published_posts(user_id)
        .filter(trips=t_trip)
        .select_related(
            "m_post_kind",
            "ref_t_entry",
            "ref_t_entry__t_reply",
            "ref_t_entry__t_bookmark",
            "ref_t_entry__t_checkin",
            "ref_t_entry__t_location",
        )
        .order_by("dt_published")
    )


def get_points_for_trips(trips: Iterable[trip_models.TTrip], user_id: int | None) -> dict[int, list[Point]]:
    """
    Get the Points of the listed, live posts the user may see in the passed in trips.

    The results are grouped by trip.id.
    """

    visible_posts = post_queries.get_visible_published_posts(user_id).exclude(visibility=constants.Visibility.UNLISTED)
    locations = (
        entry_models.TLocation.objects.filter(t_entry__t_post__trips__in=trips)
        .filter(t_entry__t_post__in=visible_posts)
        .annotate(trip_id=F("t_entry__t_post__trips__pk"))
        .values_list("trip_id", "point")
    )
    t_location_points: dict[int, list[Point]] = {}
    # Group points by trip
    for trip_id, point in locations:
        points = t_location_points.get(trip_id, [])
        points.append(point)
        t_location_points[trip_id] = points
    return t_location_points
