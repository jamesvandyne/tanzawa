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
