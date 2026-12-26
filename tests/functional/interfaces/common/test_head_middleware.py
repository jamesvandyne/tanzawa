from wsgiref import util as wsgi_util

import pytest
from django import db, urls
from django.core import signals
from django.core.handlers import wsgi
from django.test import client as test_client


@pytest.mark.django_db
class TestHeadMiddleware:
    """
    These call the WSGI app directly, because Django's test client removes the body from HEAD responses itself.
    """

    @pytest.fixture(autouse=True)
    def keep_db_connection(self):
        # Closing a response closes old connections, as at the end of a real request.
        signals.request_started.disconnect(db.close_old_connections)
        signals.request_finished.disconnect(db.close_old_connections)
        yield
        signals.request_started.connect(db.close_old_connections)
        signals.request_finished.connect(db.close_old_connections)

    @pytest.fixture
    def send(self):
        app = wsgi.WSGIHandler()

        def _send(method, path, **headers):
            environ = test_client.RequestFactory().generic(method, path, headers=headers).environ
            # As uWSGI does, so files take the same path as in production.
            environ["wsgi.file_wrapper"] = wsgi_util.FileWrapper
            sent = {}

            def start_response(status, response_headers, exc_info=None):
                sent.update(status=status, headers=dict(response_headers))

            result = app(environ, start_response)
            try:
                body = b"".join(result)
            finally:
                result.close()
            return sent["status"], sent["headers"], body

        return _send

    @pytest.fixture
    def feed_url(self, factory):
        factory.StatusEntry(t_post=factory.PublishedNotePost())
        return urls.reverse("public:feed")

    @pytest.fixture
    def file_url(self, factory, settings, tmp_path):
        settings.MEDIA_ROOT = tmp_path
        return factory.File().get_absolute_url()

    def test_page_has_headers_but_no_body(self, send, feed_url):
        get_status, get_headers, get_body = send("GET", feed_url)
        status, headers, body = send("HEAD", feed_url)

        assert get_body
        assert body == b""
        assert status == get_status == "200 OK"
        assert headers["Content-Length"] == get_headers["Content-Length"] == str(len(get_body))

    def test_gzipped_page_has_no_body(self, send, feed_url):
        _, headers, body = send("HEAD", feed_url, **{"Accept-Encoding": "gzip"})

        assert body == b""
        assert headers["Content-Encoding"] == "gzip"
        assert int(headers["Content-Length"]) > 0

    def test_file_has_headers_but_no_body(self, send, file_url):
        _, _, get_body = send("GET", file_url)
        status, headers, body = send("HEAD", file_url)

        assert get_body == b"photo"
        assert body == b""
        assert status == "200 OK"
        assert headers["Content-Length"] == "5"
