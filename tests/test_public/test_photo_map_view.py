import datetime

import pytest
from django.contrib.gis.geos import Point
from django.urls import reverse

from core.constants import Visibility
from domain.files import queries as file_queries
from tests import factories

UTC = datetime.timezone.utc


@pytest.fixture(autouse=True)
def frozen_now(time_machine):
    time_machine.move_to(datetime.datetime(2024, 11, 30, 12, 0, tzinfo=UTC), tick=False)


def _checkin(name: str, year: int = 2022, visibility=Visibility.PUBLIC):
    entry = factories.CheckinEntry(
        t_post__dt_published=datetime.datetime(year, 5, 1, 12, 0, tzinfo=UTC), t_post__visibility=visibility
    )
    entry.t_checkin.update_name_url(name, "https://example.test")
    return entry.t_post


def _photo(*posts, mime_type: str = "image/jpeg", point: Point | None = None):
    # Assigning a path keeps tests from writing files to MEDIA_ROOT.
    return factories.File(file="photo.jpg", posts=posts, mime_type=mime_type, point=point)


@pytest.mark.django_db
class TestGetPhotosWithLocation:
    def test_placed_at_post_location_newest_first(self):
        old = _checkin("Old Cafe", year=2019)
        new = _checkin("New Cafe", year=2023)
        old_photo, new_photo = _photo(old), _photo(new)

        pins = file_queries.get_photos_with_location(None)

        assert [p.t_file for p in pins] == [new_photo, old_photo]
        assert [p.caption for p in pins] == ["New Cafe", "Old Cafe"]
        assert pins[0].point.coords == new.ref_t_entry.t_location.point.coords

    def test_ignores_photo_exif_location(self):
        post = _checkin("Cafe")
        _photo(post, point=Point(1.0, 2.0))

        pins = file_queries.get_photos_with_location(None)

        assert pins[0].point.coords == post.ref_t_entry.t_location.point.coords

    def test_skips_posts_without_location_and_other_files(self):
        note = factories.StatusEntry(t_post=factories.PublishedNotePost()).t_post
        _photo(note, point=Point(1.0, 2.0))
        _photo(_checkin("Cafe"), mime_type="application/pdf")
        _photo()  # not attached to any post

        assert file_queries.get_photos_with_location(None) == []

    def test_photo_in_several_posts_appears_once_at_newest(self):
        old, new = _checkin("Old Cafe", year=2019), _checkin("New Cafe", year=2023)
        photo = _photo(old, new)

        pins = file_queries.get_photos_with_location(None)

        assert [(p.t_file, p.t_post) for p in pins] == [(photo, new)]

    @pytest.mark.parametrize(
        "visibility,visible_to_anonymous,visible_to_author",
        [
            (Visibility.PUBLIC, True, True),
            (Visibility.UNLISTED, False, True),
            (Visibility.PRIVATE, False, True),
        ],
    )
    def test_respects_visibility(self, visibility, visible_to_anonymous, visible_to_author):
        post = _checkin("Cafe", visibility=visibility)
        _photo(post)

        assert bool(file_queries.get_photos_with_location(None)) == visible_to_anonymous
        assert bool(file_queries.get_photos_with_location(post.p_author)) == visible_to_author

    def test_hides_draft_posts_from_their_author(self):
        post = _checkin("Cafe")
        post.m_post_status = factories.DraftNotePost().m_post_status
        post.save()
        _photo(post)

        assert file_queries.get_photos_with_location(post.p_author) == []


@pytest.mark.django_db
class TestLatestPhotoCity:
    def _photo_in(self, locality: str, year: int, visibility=Visibility.PUBLIC, **location):
        post = _checkin("Cafe", year=year, visibility=visibility)
        t_location = post.ref_t_entry.t_location
        for field, value in {"locality": locality, **location}.items():
            setattr(t_location, field, value)
        t_location.save()
        _photo(post)
        return post

    def test_city_of_newest_photo(self):
        self._photo_in("Yokohama", 2020)
        self._photo_in("Kamakura", 2023)
        self._photo_in("Hadano", 2021)
        _checkin("No photo", year=2024)

        assert file_queries.get_latest_photo_city(None) == "Kamakura"

    def test_falls_back_to_wider_area(self):
        self._photo_in("", 2022, region="Kanagawa", country_name="Japan")
        assert file_queries.get_latest_photo_city(None) == "Kanagawa"

        self._photo_in("", 2023, region="", country_name="Japan")
        assert file_queries.get_latest_photo_city(None) == "Japan"

    @pytest.mark.parametrize("visibility", [Visibility.UNLISTED, Visibility.PRIVATE])
    def test_hidden_posts_do_not_reveal_city(self, visibility):
        self._photo_in("Yokohama", 2020)
        hidden = self._photo_in("Secret City", 2023, visibility=visibility)

        assert file_queries.get_latest_photo_city(None) == "Yokohama"
        assert file_queries.get_latest_photo_city(hidden.p_author) == "Secret City"

    def test_no_photos(self):
        assert file_queries.get_latest_photo_city(None) == ""

    def test_shown_on_maps_index(self, client):
        self._photo_in("Kamakura", 2023)

        content = client.get(reverse("public:maps")).content.decode()

        assert "Last photo: Kamakura" in content
        assert "A map of my photos." in content

    def test_line_hidden_on_maps_index_without_photos(self, client):
        assert "Last photo" not in client.get(reverse("public:maps")).content.decode()


@pytest.mark.django_db
class TestPhotoMapView:
    def test_renders_photos(self, client):
        post = _checkin("Ramen & Co")
        photo = _photo(post)

        response = client.get(reverse("public:photo_map"))

        content = response.content.decode()
        assert response.status_code == 200
        assert reverse("public:get_media", args=[photo.uuid]) in content
        assert post.get_absolute_url() in content
        assert "Ramen &amp; Co" in content

    def test_empty(self, client):
        response = client.get(reverse("public:photo_map"))

        assert response.status_code == 200
        assert "No photos with a location yet" in response.content.decode()

    def test_linked_from_maps_index(self, client):
        assert reverse("public:photo_map") in client.get(reverse("public:maps")).content.decode()
