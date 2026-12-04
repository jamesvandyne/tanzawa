import datetime

import pytest

from core.constants import Visibility
from domain.trips import queries

NOW = datetime.datetime(2026, 6, 1, tzinfo=datetime.UTC)


@pytest.mark.django_db
class TestGetPointsForTrips:
    @pytest.fixture(autouse=True)
    def frozen_now(self, time_machine):
        time_machine.move_to(NOW, tick=False)

    def test_excludes_future_dated_posts(self, factory):
        trip = factory.Trip()
        live = factory.CheckinEntry(t_post__dt_published=NOW)
        future = factory.CheckinEntry(t_post__dt_published=NOW + datetime.timedelta(days=1))
        for entry in (live, future):
            entry.t_post.trips.add(trip)

        assert queries.get_points_for_trips([trip], user_id=None) == {trip.pk: [live.t_location.point]}

    @pytest.mark.parametrize("viewer,shows_private", [("anonymous", False), ("another_user", False), ("author", True)])
    def test_private_posts_only_show_for_their_author(self, factory, viewer, shows_private):
        author = factory.User()
        users = {"anonymous": None, "another_user": factory.User().pk, "author": author.pk}
        trip = factory.Trip(p_author=author)
        public = factory.CheckinEntry(t_post__p_author=author)
        private = factory.CheckinEntry(t_post__p_author=author, t_post__visibility=Visibility.PRIVATE)
        for entry in (public, private):
            entry.t_post.trips.add(trip)

        points = queries.get_points_for_trips([trip], user_id=users[viewer])[trip.pk]

        assert points == (
            [public.t_location.point, private.t_location.point] if shows_private else [public.t_location.point]
        )
