import datetime

import pytest
import pytest_lazy_fixtures
from django.urls import reverse

from core.constants import Visibility

NOW = datetime.datetime(2026, 6, 1, 12, tzinfo=datetime.UTC)
PAST = NOW - datetime.timedelta(days=1)
FUTURE = NOW + datetime.timedelta(days=1)


@pytest.fixture(autouse=True)
def frozen_now(time_machine):
    time_machine.move_to(NOW, tick=False)


@pytest.fixture
def author(factory):
    return factory.User(username="Author")


@pytest.fixture
def another_user(factory):
    return factory.User(username="Another")


@pytest.fixture
def stream(factory):
    return factory.Stream(slug="mine", visibility=Visibility.PUBLIC)


def _make(entry_factory, author, stream, summary, dt_published):
    entry = entry_factory(
        p_name=summary,
        p_summary=summary,
        e_content=f"<p>{summary}</p>",
        t_post__p_author=author,
        t_post__dt_published=dt_published,
    )
    entry.t_post.streams.add(stream)
    return entry


@pytest.mark.django_db
class TestListingsHideFutureDatedPosts:
    @pytest.mark.parametrize(
        "url_name,url_args,entry_factory_name",
        [
            ("public:home", [], "StatusEntry"),
            ("public:blog", [], "StatusEntry"),
            ("public:author", ["Author"], "StatusEntry"),
            ("public:stream", ["mine"], "StatusEntry"),
            ("public:search", [], "StatusEntry"),
            ("public:bookmarks", [], "BookmarkEntry"),
            ("public:feed", [], "StatusEntry"),
            ("public:stream_feed", ["mine"], "StatusEntry"),
        ],
    )
    @pytest.mark.parametrize("login_user", [None, pytest_lazy_fixtures.lf("author")])
    def test_shows_live_posts_and_hides_future_ones(
        self, client, factory, author, stream, login_user, url_name, url_args, entry_factory_name
    ):
        entry_factory = getattr(factory, entry_factory_name)
        _make(entry_factory, author, stream, "Already live post", PAST)
        _make(entry_factory, author, stream, "Scheduled future post", FUTURE)
        if login_user:
            client.force_login(login_user)

        response = client.get(reverse(url_name, args=url_args))

        assert response.status_code == 200
        content = response.content.decode()
        assert "Already live post" in content
        assert "Scheduled future post" not in content


@pytest.mark.django_db
class TestPermalinkOfFutureDatedPost:
    @pytest.mark.parametrize(
        "login_user,status_code",
        [
            (None, 404),
            (pytest_lazy_fixtures.lf("another_user"), 404),
            (pytest_lazy_fixtures.lf("author"), 200),
        ],
    )
    def test_only_the_author_can_open_it(self, client, factory, author, another_user, login_user, status_code):
        entry = factory.StatusEntry(t_post__p_author=author, t_post__dt_published=FUTURE)
        if login_user:
            client.force_login(login_user)

        response = client.get(entry.t_post.get_absolute_url())

        assert response.status_code == status_code

    @pytest.mark.parametrize(
        "login_user", [None, pytest_lazy_fixtures.lf("another_user"), pytest_lazy_fixtures.lf("author")]
    )
    def test_live_post_is_unchanged(self, client, factory, author, another_user, login_user):
        entry = factory.StatusEntry(t_post__p_author=author, t_post__dt_published=PAST)
        if login_user:
            client.force_login(login_user)

        response = client.get(entry.t_post.get_absolute_url())

        assert response.status_code == 200
