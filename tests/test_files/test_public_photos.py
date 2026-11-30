import datetime

import pytest
from django.urls import reverse

from core.constants import Visibility
from domain.files import queries as file_queries
from tests import factories

NOW = datetime.datetime(2024, 11, 30, 12, 0, tzinfo=datetime.timezone.utc)


@pytest.fixture(autouse=True)
def frozen_now(time_machine):
    time_machine.move_to(NOW, tick=False)


def _post(days_ago: int = 1, visibility: Visibility = Visibility.PUBLIC):
    return factories.PublishedNotePost(dt_published=NOW - datetime.timedelta(days=days_ago), visibility=visibility)


def _draft(dt_published: datetime.datetime | None = None):
    return factories.DraftNotePost(dt_published=dt_published)


def _photo(*posts, mime_type: str = "image/jpeg"):
    # Assigning a path keeps tests from writing files to MEDIA_ROOT.
    return factories.File(file="photo.jpg", posts=posts, mime_type=mime_type)


@pytest.mark.django_db
class TestGetPublicPhotos:
    def test_public_photos_newest_first(self):
        oldest = _photo(_post(days_ago=3))
        newest = _photo(_post(days_ago=1))
        middle = _photo(_post(days_ago=2))

        assert list(file_queries.get_public_photos()) == [newest, middle, oldest]

    def test_limit_keeps_newest(self):
        photos = [_photo(_post(days_ago=days_ago)) for days_ago in range(1, 5)]

        assert list(file_queries.get_public_photos(limit=2)) == photos[:2]

    def test_includes_post_published_now(self):
        photo = _photo(_post(days_ago=0))

        assert list(file_queries.get_public_photos()) == [photo]

    @pytest.mark.parametrize("visibility", [Visibility.PRIVATE, Visibility.UNLISTED])
    def test_hides_non_public_posts(self, visibility):
        _photo(_post(visibility=visibility))

        assert list(file_queries.get_public_photos()) == []

    @pytest.mark.parametrize("dt_published", [None, NOW - datetime.timedelta(days=1)])
    def test_hides_drafts(self, dt_published):
        _photo(_draft(dt_published))

        assert list(file_queries.get_public_photos()) == []

    def test_hides_scheduled_posts(self):
        _photo(_post(days_ago=-1))

        assert list(file_queries.get_public_photos()) == []

    def test_hides_non_images_and_unattached_files(self):
        _photo(_post(), mime_type="application/pdf")
        _photo()

        assert list(file_queries.get_public_photos()) == []

    @pytest.mark.parametrize("visibility", [Visibility.PRIVATE, Visibility.UNLISTED])
    def test_shows_photo_also_on_non_public_post(self, visibility):
        photo = _photo(_post(), _post(visibility=visibility))

        assert list(file_queries.get_public_photos()) == [photo]

    def test_conditions_must_hold_on_a_single_post(self):
        # Published but private, public but draft, and public but scheduled: none is publicly viewable.
        _photo(_post(visibility=Visibility.PRIVATE), _draft(NOW - datetime.timedelta(days=1)), _post(days_ago=-1))

        assert list(file_queries.get_public_photos()) == []

    def test_photo_on_several_posts_appears_once_at_newest(self):
        shared = _photo(_post(days_ago=4), _post(days_ago=1))
        other = _photo(_post(days_ago=2))

        assert list(file_queries.get_public_photos()) == [shared, other]

    def test_duplicates_do_not_consume_limit(self):
        shared = _photo(_post(days_ago=1), _post(days_ago=2))
        other = _photo(_post(days_ago=3))

        assert list(file_queries.get_public_photos(limit=2)) == [shared, other]

    def test_non_public_posts_do_not_affect_order(self):
        shared = _photo(
            _post(days_ago=3),
            _post(days_ago=1, visibility=Visibility.PRIVATE),
            _draft(NOW),
            _post(days_ago=-1),
        )
        other = _photo(_post(days_ago=2))

        assert list(file_queries.get_public_photos()) == [other, shared]


@pytest.mark.django_db
class TestHomePhotoGrid:
    def test_shows_only_public_photos(self, client, m_post_kinds):
        public = _photo(_post())
        private = _photo(_post(visibility=Visibility.PRIVATE))

        content = client.get(reverse("public:home")).content.decode()

        assert str(public.uuid) in content
        assert str(private.uuid) not in content
