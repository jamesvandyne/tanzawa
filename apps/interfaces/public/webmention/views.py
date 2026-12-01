from django import http
from django.views.decorators import csrf
from django.views.decorators import http as http_decorators
from webmention import models as webmention_models
from webmention import resolution

from application.indieweb import webmentions


@csrf.csrf_exempt
@http_decorators.require_POST
def receive(request: http.HttpRequest) -> http.HttpResponse:
    """
    Receive a webmention.

    Overrides django-webmention's receive view (webmention.views.receive), which rejects the urls of posts
    imported from WordPress, as those are redirected by the 404 handler and have no route to resolve to.
    core/urls.py serves it in place of django-webmention's urls.
    """
    source = request.POST.get("source")
    target = request.POST.get("target")
    if source is None or target is None:
        return http.HttpResponseBadRequest("webmention source and/or target not in request")

    if not (resolution.url_resolves(target) or webmentions.has_post_for_url(target)):
        return http.HttpResponseBadRequest("Target URL did not resolve to a resource on the server")

    try:
        try:
            webmention = webmention_models.WebMentionResponse.objects.get(source=source, response_to=target)
        except webmention_models.WebMentionResponse.DoesNotExist:
            webmention = webmention_models.WebMentionResponse()

        try:
            response_body = resolution.fetch_and_validate_source(source, target)
        except (resolution.SourceFetchError, resolution.TargetNotFoundError) as e:
            webmention.invalidate()
            return http.HttpResponseBadRequest(str(e))

        webmention.update(source, target, response_body)
    except Exception as e:
        return http.HttpResponseServerError(str(e))

    return http.HttpResponse("The webmention was successfully received", status=202)
