import pytest
from django.urls import reverse

from data.files.models import TFormattedImage
from tests import factories


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    # Serve from a throwaway directory so the factory writes real bytes we can stream back.
    settings.MEDIA_ROOT = str(tmp_path)


@pytest.mark.django_db
class TestGetMediaServing:
    def _url(self, t_file):
        return reverse("public:get_media", args=[t_file.uuid])

    def test_image_served_inline(self, client):
        t_file = factories.File(mime_type="image/jpeg")
        response = client.get(self._url(t_file))
        assert response.status_code == 200
        assert "attachment" not in response.get("Content-Disposition", "")

    def test_html_upload_forced_to_attachment(self, client):
        t_file = factories.File(filename="x.html", mime_type="text/html")
        response = client.get(self._url(t_file))
        assert response.status_code == 200
        assert response.get("Content-Disposition", "").startswith("attachment")

    def test_svg_upload_forced_to_attachment(self, client):
        t_file = factories.File(filename="x.svg", mime_type="image/svg+xml")
        response = client.get(self._url(t_file))
        assert response.status_code == 200
        assert response.get("Content-Disposition", "").startswith("attachment")

    def test_media_response_sets_restrictive_csp(self, client):
        t_file = factories.File(mime_type="image/jpeg")
        response = client.get(self._url(t_file))
        assert "sandbox" in response["Content-Security-Policy"]

    def test_disallowed_size_is_ignored_and_creates_no_variant(self, client):
        t_file = factories.File(mime_type="image/jpeg")
        # A size outside the allow-list must not trigger on-demand processing.
        response = client.get(self._url(t_file), {"s": "99999"})
        assert response.status_code == 200
        assert TFormattedImage.objects.count() == 0

    def test_non_integer_size_does_not_error(self, client):
        t_file = factories.File(mime_type="image/jpeg")
        response = client.get(self._url(t_file), {"s": "abc"})
        assert response.status_code == 200
