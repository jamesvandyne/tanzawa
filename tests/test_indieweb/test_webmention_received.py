import pytest
from django.template import loader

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

    def test_creates_moderation_record_for_source_without_h_entry(self, factory):
        t_post = factory.StatusEntry().t_post
        response_to = f"https://example.com{t_post.get_absolute_url()}"

        webmention = factory.WebMentionResponse(
            response_to=response_to, response_body=f'<a href="{response_to}">A post</a>'
        )

        t_webmention = indieweb_models.TWebmention.objects.get()
        assert t_webmention.t_webmention_response == webmention
        assert t_webmention.t_post == t_post
        assert t_webmention.microformat_data == {}

    def test_resets_moderation_when_source_no_longer_has_h_entry(self, factory):
        t_post = factory.StatusEntry().t_post
        webmention = factory.WebMentionResponse(response_to=f"https://example.com{t_post.get_absolute_url()}")
        indieweb_models.TWebmention.objects.get().set_approval(approved=True)

        webmention.response_body = f'<a href="{webmention.response_to}">A post</a>'
        webmention.save()

        t_webmention = indieweb_models.TWebmention.objects.get()
        assert t_webmention.approval_status is None
        assert t_webmention.microformat_data == {}

    @pytest.mark.parametrize("template", ["public/fragments/webmention.html", "indieweb/webmention/webmention.html"])
    def test_renders_webmention_for_source_without_h_entry(self, factory, template):
        t_post = factory.StatusEntry().t_post
        factory.WebMentionResponse(
            response_to=f"https://example.com{t_post.get_absolute_url()}",
            response_body="<p>No microformats</p>",
            source="https://source.example/a-mention",
        )

        html = loader.render_to_string(template, {"t_webmention": indieweb_models.TWebmention.objects.get()})

        assert "https://source.example/a-mention" in html
        assert "Unknown" in html
