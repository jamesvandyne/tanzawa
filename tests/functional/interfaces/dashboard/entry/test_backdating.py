import datetime
from unittest import mock

import pytest
from django.urls import reverse

from data.entry import models as entry_models

NOW = datetime.datetime(2026, 6, 1, 12, tzinfo=datetime.UTC)
PAST = datetime.datetime(2024, 3, 10, 8, 30, tzinfo=datetime.UTC)
EARLIER = datetime.datetime(2023, 1, 2, 3, 4, tzinfo=datetime.UTC)
FUTURE = NOW + datetime.timedelta(days=1)


@pytest.fixture(autouse=True)
def frozen_now(time_machine):
    time_machine.move_to(NOW, tick=False)


@pytest.fixture(autouse=True)
def ronkyuu_mock():
    with mock.patch("application.indieweb.webmentions.ronkyuu") as ronkyuu:
        ronkyuu.return_value = []
        yield ronkyuu


@pytest.fixture
def admin(client, factory):
    user = factory.User()
    client.force_login(user)
    return user


def _payload(status: str, dt_published: str) -> dict[str, str]:
    return {
        "e_content": "<div>Hello</div>",
        "syndication-TOTAL_FORMS": "0",
        "syndication-INITIAL_FORMS": "0",
        "syndication-MIN_NUM_FORMS": "0",
        "syndication-MAX_NUM_FORMS": "1000",
        "m_post_status": status,
        "dt_published": dt_published,
        "visibility": "1",
        "t_trip": "",
    }


def _newest_post():
    return entry_models.TEntry.objects.latest("pk").t_post


@pytest.mark.django_db
class TestPublishDateField:
    @pytest.mark.parametrize("url_name", ["status_create", "article_create", "reply_create", "bookmark_create"])
    def test_create_forms_show_the_field(self, client, admin, url_name):
        response = client.get(reverse(url_name))

        assert response.status_code == 200
        content = response.content.decode()
        assert 'name="dt_published"' in content
        assert 'type="datetime-local"' in content

    @pytest.mark.parametrize(
        "url_name,entry_factory_name",
        [
            ("status_edit", "StatusEntry"),
            ("article_edit", "ArticleEntry"),
            ("reply_edit", "ReplyEntry"),
            ("bookmark_edit", "BookmarkEntry"),
            ("checkin_edit", "CheckinEntry"),
        ],
    )
    def test_edit_forms_show_the_stored_date_in_utc(self, client, admin, factory, url_name, entry_factory_name):
        entry = getattr(factory, entry_factory_name)(t_post__dt_published=PAST)

        response = client.get(reverse(url_name, args=[entry.pk]))

        assert response.status_code == 200
        content = response.content.decode()
        assert 'name="dt_published"' in content
        assert 'value="2024-03-10T08:30:00+00:00"' in content
        assert 'type="datetime-local"' in content


@pytest.mark.django_db
class TestBackdateOnCreate:
    def test_published_post_keeps_the_entered_date(self, client, admin):
        response = client.post(reverse("status_create"), _payload("published", "2024-03-10T08:30:00.000Z"))

        assert response.status_code == 302
        t_post = _newest_post()
        assert t_post.m_post_status.key == "published"
        assert t_post.dt_published == PAST

    def test_empty_date_publishes_now(self, client, admin):
        response = client.post(reverse("status_create"), _payload("published", ""))

        assert response.status_code == 302
        assert _newest_post().dt_published == NOW

    def test_draft_keeps_the_entered_date(self, client, admin):
        response = client.post(reverse("status_create"), _payload("draft", "2024-03-10T08:30:00.000Z"))

        assert response.status_code == 302
        t_post = _newest_post()
        assert t_post.m_post_status.key == "draft"
        assert t_post.dt_published == PAST

    def test_future_date_is_rejected(self, client, admin):
        entry_count = entry_models.TEntry.objects.count()

        response = client.post(reverse("status_create"), _payload("published", FUTURE.isoformat()))

        assert response.status_code == 422
        assert "can&#x27;t be in the future" in response.content.decode()
        assert entry_models.TEntry.objects.count() == entry_count


@pytest.mark.django_db
class TestBackdateOnEdit:
    def test_live_post_date_can_be_changed(self, client, admin, factory):
        entry = factory.StatusEntry(t_post__dt_published=PAST)

        response = client.post(reverse("status_edit", args=[entry.pk]), _payload("published", EARLIER.isoformat()))

        assert response.status_code == 302
        entry.t_post.refresh_from_db()
        assert entry.t_post.dt_published == EARLIER

    def test_empty_date_keeps_a_live_posts_date(self, client, admin, factory):
        entry = factory.StatusEntry(t_post__dt_published=PAST)

        response = client.post(reverse("status_edit", args=[entry.pk]), _payload("published", ""))

        assert response.status_code == 302
        entry.t_post.refresh_from_db()
        assert entry.t_post.dt_published == PAST

    def test_draft_keeps_its_date_and_publishing_it_later_keeps_it(self, client, admin, factory):
        entry = factory.StatusEntry(t_post=factory.DraftNotePost())

        client.post(reverse("status_edit", args=[entry.pk]), _payload("draft", PAST.isoformat()))
        entry.t_post.refresh_from_db()
        assert entry.t_post.m_post_status.key == "draft"
        assert entry.t_post.dt_published == PAST

        client.post(reverse("status_edit", args=[entry.pk]), _payload("published", PAST.isoformat()))
        entry.t_post.refresh_from_db()
        assert entry.t_post.m_post_status.key == "published"
        assert entry.t_post.dt_published == PAST

    def test_publishing_an_undated_draft_uses_now(self, client, admin, factory):
        entry = factory.StatusEntry(t_post=factory.DraftNotePost())

        client.post(reverse("status_edit", args=[entry.pk]), _payload("published", ""))

        entry.t_post.refresh_from_db()
        assert entry.t_post.dt_published == NOW

    def test_future_date_is_rejected(self, client, admin, factory):
        entry = factory.StatusEntry(t_post__dt_published=PAST)

        response = client.post(reverse("status_edit", args=[entry.pk]), _payload("published", FUTURE.isoformat()))

        assert "can&#x27;t be in the future" in response.content.decode()
        entry.t_post.refresh_from_db()
        assert entry.t_post.dt_published == PAST
