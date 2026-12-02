from unittest import mock

import pytest
from django import urls
from webmention import models as webmention_models

from data.indieweb import models as indieweb_models

SOURCE = "https://source.example/a-mention"


@pytest.mark.django_db
class TestReceive:
    @pytest.fixture
    def source_response(self):
        with mock.patch("webmention.resolution.requests.get") as get:
            get.return_value.status_code = 200
            get.return_value.text = ""
            yield get.return_value

    @pytest.fixture
    def send(self, client, source_response):
        def _send(target):
            source_response.text = f'<a href="{target}">A post</a>'
            return self._post(client, target)

        return _send

    def _post(self, client, target):
        return client.post(urls.reverse("webmention:receive"), {"source": SOURCE, "target": target}, format="multipart")

    def test_endpoint_url(self):
        assert urls.reverse("webmention:receive") == "/webmention/receive"

    def test_accepts_wordpress_path(self, factory, send):
        t_post = factory.StatusEntry().t_post
        wordpress_post = factory.WordpressPost(t_post=t_post, path="/2020/01/01/a-post/")

        response = send(f"https://example.com{wordpress_post.path}")

        assert response.status_code == 202
        assert indieweb_models.TWebmention.objects.get().t_post == t_post

    def test_accepts_post_url(self, factory, send):
        t_post = factory.StatusEntry().t_post

        response = send(f"https://example.com{t_post.get_absolute_url()}")

        assert response.status_code == 202
        assert indieweb_models.TWebmention.objects.get().t_post == t_post

    def test_accepts_url_that_resolves_without_a_post(self, send):
        response = send("https://example.com/search/")

        assert response.status_code == 202
        assert not indieweb_models.TWebmention.objects.exists()

    def test_rejects_unknown_wordpress_path(self, factory, send):
        factory.WordpressPost(t_post=factory.StatusEntry().t_post, path="/2020/01/01/a-post/")

        response = send("https://example.com/2020/01/01/another-post/")

        assert response.status_code == 400
        assert not webmention_models.WebMentionResponse.objects.exists()

    def test_rejects_wordpress_path_that_is_not_imported(self, factory, send):
        wordpress_post = factory.WordpressPost(t_post=None)

        response = send(f"https://example.com{wordpress_post.path}")

        assert response.status_code == 400
        assert not webmention_models.WebMentionResponse.objects.exists()

    def test_updates_existing_webmention(self, factory, send):
        target = f"https://example.com{factory.StatusEntry().t_post.get_absolute_url()}"

        send(target)
        response = send(target)

        assert response.status_code == 202
        assert webmention_models.WebMentionResponse.objects.count() == 1

    def test_invalidates_webmention_when_source_drops_target(self, factory, client, send, source_response):
        target = f"https://example.com{factory.StatusEntry().t_post.get_absolute_url()}"
        send(target)
        source_response.text = "No link"

        response = self._post(client, target)

        assert response.status_code == 400
        assert webmention_models.WebMentionResponse.objects.get().current is False

    def test_rejects_source_that_cannot_be_fetched(self, factory, client, source_response):
        source_response.status_code = 404

        response = self._post(client, f"https://example.com{factory.StatusEntry().t_post.get_absolute_url()}")

        assert response.status_code == 400
        assert not webmention_models.WebMentionResponse.objects.exists()

    def test_reports_unexpected_error(self, factory, client):
        target = f"https://example.com{factory.StatusEntry().t_post.get_absolute_url()}"

        with mock.patch("webmention.resolution.requests.get", side_effect=ConnectionError("Unreachable")):
            response = self._post(client, target)

        assert response.status_code == 500

    @pytest.mark.parametrize("data", [{"source": SOURCE}, {"target": SOURCE}, {}])
    def test_requires_source_and_target(self, client, data):
        response = client.post(urls.reverse("webmention:receive"), data, format="multipart")

        assert response.status_code == 400

    def test_requires_post(self, client):
        assert client.get(urls.reverse("webmention:receive")).status_code == 405
