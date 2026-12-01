import pytest

from data.indieweb import models as indieweb_models


@pytest.mark.django_db
class TestWebmentionReceived:
    def test_creates_moderation_record_for_mentioned_post(self, factory):
        t_entry = factory.StatusEntry()
        t_post = t_entry.t_post

        webmention = factory.WebMentionResponse(response_to=f"https://example.com{t_post.get_absolute_url()}")

        t_webmention = indieweb_models.TWebmention.objects.get()
        assert t_webmention.t_webmention_response == webmention
        assert t_webmention.t_post == t_post
        assert t_webmention.approval_status is None

    def test_creates_moderation_record_for_wordpress_path(self, factory):
        t_post = factory.StatusEntry().t_post
        wordpress_post = factory.WordpressPost(t_post=t_post)

        webmention = factory.WebMentionResponse(response_to=f"https://example.com{wordpress_post.path}")

        t_webmention = indieweb_models.TWebmention.objects.get()
        assert t_webmention.t_webmention_response == webmention
        assert t_webmention.t_post == t_post

    def test_ignores_url_that_matches_no_post(self, factory):
        factory.WordpressPost(t_post=factory.StatusEntry().t_post)

        webmention = factory.WebMentionResponse(response_to="https://example.com/not-a-post")

        assert webmention.pk is not None
        assert not indieweb_models.TWebmention.objects.exists()
