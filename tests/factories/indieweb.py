import factory
from webmention import models as webmention_models


class WebMentionResponse(factory.django.DjangoModelFactory):
    class Meta:
        model = webmention_models.WebMentionResponse

    source = "https://example.com/a-reply"
    response_body = factory.LazyAttribute(
        lambda o: f'<div class="h-entry"><a class="u-in-reply-to" href="{o.response_to}">In reply to</a></div>'
    )
