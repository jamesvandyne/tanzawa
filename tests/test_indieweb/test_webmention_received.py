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
