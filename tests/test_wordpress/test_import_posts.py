from unittest import mock

import pytest
from django import urls
from django.core.files import base

from interfaces.dashboard.wordpress import views
from tests import factories

EXPORT = """<rss><channel><item>
<title></title>
<guid isPermaLink="false">https://example.com/?p=1</guid>
<description></description>
<encoded><![CDATA[{content}]]></encoded>
<post_date_gmt>2020-10-21 21:18:16</post_date_gmt>
<status>publish</status>
</item></channel></rss>"""


@pytest.mark.django_db
class TestImportPosts:
    @pytest.fixture(autouse=True)
    def media_root(self, settings, tmp_path):
        settings.MEDIA_ROOT = str(tmp_path)

    def test_sanitizes_content(self, client):
        content = (
            '<p class="lead">Hello</p><script>alert(1)</script><img src="x" onerror="alert(2)">'
            '<video src="https://example.com/a.mp4" controls></video>'
        )
        export_file = base.ContentFile(EXPORT.format(content=content).encode(), name="export.xml")
        t_wordpress_post = factories.WordpressPost(
            t_wordpress__export_file=export_file, guid="https://example.com/?p=1"
        )
        client.force_login(factories.User())
        url = urls.reverse("wordpress:import_posts", args=[t_wordpress_post.t_wordpress_id])

        # The form saves whatever it is given, so check the content that reaches it.
        with mock.patch.object(views, "CreateStatusForm") as form_class:
            form_class.return_value.is_valid.return_value = False
            assert client.post(url).status_code == 200

        e_content = form_class.call_args.kwargs["data"]["e_content"]
        assert "<script" not in e_content
        assert "onerror" not in e_content
        assert '<p class="lead">Hello</p>' in e_content
        assert "<video" in e_content
