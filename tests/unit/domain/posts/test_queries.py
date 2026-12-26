import datetime

import pytest

from core import constants
from domain.posts import queries


@pytest.mark.django_db
class TestGetVisiblePublishedPosts:
    @pytest.fixture(autouse=True)
    def frozen_now(self, time_machine):
        time_machine.move_to(datetime.datetime(2026, 6, 1, tzinfo=datetime.UTC), tick=False)

    @pytest.fixture
    def author(self, factory):
        return factory.User()

    @pytest.fixture
    def posts(self, factory, author):
        published = datetime.datetime(2025, 1, 1, tzinfo=datetime.UTC)
        return {
            visibility: factory.PublishedNotePost(p_author=author, dt_published=published, visibility=visibility)
            for visibility in constants.Visibility
        } | {"draft": factory.DraftNotePost(p_author=author, dt_published=published)}

    def test_anonymous_sees_only_public(self, posts):
        assert set(queries.get_visible_published_posts(None)) == {posts[constants.Visibility.PUBLIC]}

    def test_author_sees_unlisted_and_private_but_not_drafts(self, posts, author):
        assert set(queries.get_visible_published_posts(author.pk)) == {
            posts[constants.Visibility.PUBLIC],
            posts[constants.Visibility.UNLISTED],
            posts[constants.Visibility.PRIVATE],
        }


@pytest.mark.django_db
class TestGetPublicPostsForUser:
    def test_loads_posts_and_entry_details_in_one_query(self, factory, django_assert_num_queries):
        factory.StatusEntry()
        factory.ReplyEntry()
        factory.CheckinEntry()

        with django_assert_num_queries(1):
            entries = [t_post.ref_t_entry for t_post in queries.get_public_posts_for_user(None)]
            details = [[hasattr(entry, name) for name in ("t_reply", "t_location", "t_checkin")] for entry in entries]

        assert sorted(details) == [[False, False, False], [False, True, True], [True, False, False]]


@pytest.mark.django_db
class TestGetClusterMapCheckins:
    @pytest.fixture(autouse=True)
    def frozen_now(self, time_machine):
        time_machine.move_to(datetime.datetime(2026, 6, 1, tzinfo=datetime.UTC), tick=False)

    @pytest.fixture
    def author(self, factory):
        return factory.User()

    @pytest.fixture
    def checkins(self, factory, author):
        return {
            visibility: factory.CheckinEntry(t_post__p_author=author, t_post__visibility=visibility).t_post
            for visibility in constants.Visibility
        }

    @pytest.fixture
    def note(self, factory, author):
        return factory.PublishedNotePost(p_author=author)

    def test_anonymous_sees_only_public_checkins(self, checkins, note):
        assert {checkin.uuid for checkin in queries.get_cluster_map_checkins(None)} == {
            checkins[constants.Visibility.PUBLIC].uuid
        }

    def test_author_sees_unlisted_and_private_checkins(self, checkins, note, author):
        assert {checkin.uuid for checkin in queries.get_cluster_map_checkins(author)} == {
            checkins[constants.Visibility.PUBLIC].uuid,
            checkins[constants.Visibility.UNLISTED].uuid,
            checkins[constants.Visibility.PRIVATE].uuid,
        }

    def test_returns_name_and_point(self, checkins):
        t_post = checkins[constants.Visibility.PUBLIC]

        assert queries.get_cluster_map_checkins(None) == [
            queries.ClusterMapCheckin(
                uuid=t_post.uuid,
                name=t_post.ref_t_entry.t_checkin.name,
                point=t_post.ref_t_entry.t_location.point,
            )
        ]


@pytest.mark.django_db
class TestFutureDatedPosts:
    NOW = datetime.datetime(2026, 6, 1, tzinfo=datetime.UTC)

    @pytest.fixture(autouse=True)
    def frozen_now(self, time_machine):
        time_machine.move_to(self.NOW, tick=False)

    @pytest.fixture
    def author(self, factory):
        return factory.User()

    @pytest.fixture
    def live(self, factory, author):
        return factory.StatusEntry(t_post__p_author=author, t_post__dt_published=self.NOW).t_post

    @pytest.fixture
    def future(self, factory, author):
        return factory.StatusEntry(
            t_post__p_author=author, t_post__dt_published=self.NOW + datetime.timedelta(seconds=1)
        ).t_post

    @pytest.mark.parametrize("as_author", [False, True])
    def test_visible_published_posts_exclude_future_posts(self, live, future, author, as_author):
        user_id = author.pk if as_author else None

        assert set(queries.get_visible_published_posts(user_id)) == {live}

    @pytest.mark.parametrize("as_author", [False, True])
    def test_public_posts_exclude_future_posts(self, live, future, author, as_author):
        assert set(queries.get_public_posts_for_user(author if as_author else None)) == {live}

    @pytest.mark.parametrize("as_author", [False, True])
    def test_listed_entries_exclude_future_and_unlisted_posts(self, factory, live, future, author, as_author):
        factory.StatusEntry(t_post__p_author=author, t_post__visibility=constants.Visibility.UNLISTED)
        factory.StatusEntry(t_post=factory.DraftNotePost(p_author=author))
        user_id = author.pk if as_author else None

        assert {entry.t_post for entry in queries.get_listed_entries(user_id)} == {live}

    def test_permalink_posts_include_future_post_for_its_author_only(self, factory, live, future, author):
        another_user = factory.User()

        assert set(queries.get_permalink_posts(author.pk)) == {live, future}
        assert set(queries.get_permalink_posts(another_user.pk)) == {live}
        assert set(queries.get_permalink_posts(None)) == {live}
