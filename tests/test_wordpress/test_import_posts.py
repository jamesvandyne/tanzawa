import pathlib
import re

import pytest
from django import urls
from django.core.files import base

from core import constants
from data.entry import models as entry_models
from data.indieweb import constants as indieweb_constants
from data.wordpress import models as wordpress_models
from tests import factories

FIXTURES = pathlib.Path("tests/fixtures")

EXPORT = """<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0"
    xmlns:excerpt="http://wordpress.org/export/1.2/excerpt/"
    xmlns:content="http://purl.org/rss/1.0/modules/content/"
    xmlns:dc="http://purl.org/dc/elements/1.1/"
    xmlns:wp="http://wordpress.org/export/1.2/">
<channel>{items}</channel>
</rss>"""

ITEM = """<item>
<title><![CDATA[{title}]]></title>
<link>https://example.com/2020/10/21/{post_id}.html</link>
<guid isPermaLink="false">https://example.com/?p={post_id}</guid>
<content:encoded><![CDATA[{content}]]></content:encoded>
<excerpt:encoded><![CDATA[]]></excerpt:encoded>
<wp:post_date_gmt><![CDATA[{date}]]></wp:post_date_gmt>
<wp:status><![CDATA[{status}]]></wp:status>
<wp:post_password><![CDATA[{password}]]></wp:post_password>
<category domain="category" nicename="travel"><![CDATA[Travel]]></category>
{meta}
</item>"""


def _item(
    post_id=1, title="", content="Hello", date="2020-10-21 21:18:16", status="publish", password="", meta=""
) -> str:
    return ITEM.format(
        post_id=post_id, title=title, content=content, date=date, status=status, password=password, meta=meta
    )


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


@pytest.mark.django_db
class TestImportPosts:
    @pytest.fixture(autouse=True)
    def media_root(self, settings, tmp_path):
        settings.MEDIA_ROOT = str(tmp_path)

    @pytest.fixture
    def user(self):
        return factories.User()

    @pytest.fixture
    def import_items(self, client, user):
        """
        Upload an export with the given items, and import its posts.
        """
        client.force_login(user)

        def _import(*items: str):
            export_file = base.ContentFile(EXPORT.format(items="".join(items)).encode(), name="export.xml")
            t_wordpress = factories.Wordpress(export_file=export_file)
            for item in items:
                guid = re.search(r"<guid.*?>(.*?)</guid>", item)[1]
                factories.WordpressPost(t_wordpress=t_wordpress, guid=guid)
            return self._post(client, t_wordpress)

        return _import

    def _post(self, client, t_wordpress):
        response = client.post(urls.reverse("wordpress:import_posts", args=[t_wordpress.pk]))
        assert response.status_code == 200
        return response

    def test_imports_status(self, import_items, user):
        import_items(_item(content="Hello"))

        entry = entry_models.TEntry.objects.get()
        assert entry.is_note
        assert entry.e_content == "<p>Hello</p>"
        assert entry.p_summary == "Hello"
        assert entry.t_post.p_author == user
        assert entry.t_post.m_post_status.key == indieweb_constants.MPostStatuses.published
        assert entry.t_post.visibility == constants.Visibility.PUBLIC
        assert entry.t_post.dt_published.isoformat() == "2020-10-21T21:18:16+00:00"
        assert wordpress_models.TWordpressPost.objects.get().t_post == entry.t_post

    def test_imports_article(self, import_items):
        import_items(_fixture("post.xml"))

        entry = entry_models.TEntry.objects.get()
        assert entry.is_article
        assert entry.p_name == "The Week #10"

    def test_imports_reply(self, import_items):
        import_items(_fixture("replyto.xml"))

        entry = entry_models.TEntry.objects.get()
        assert entry.is_reply
        assert entry.p_name == ""
        assert entry.t_reply.u_in_reply_to == "https://jamesg.blog/2020/10/19/a-conflict-with-rss"
        assert entry.t_reply.title == "A Conflict with RSS"
        assert entry.t_reply.author == "capjamesg"
        assert entry.t_reply.quote == "On my vacation, I took some time away from technology."

    def test_imports_bookmark(self, import_items):
        import_items(_fixture("bookmark.xml"))

        entry = entry_models.TEntry.objects.get()
        assert entry.is_bookmark
        assert entry.t_bookmark.u_bookmark_of == "https://www.nikkei.com/article/DGXMZO65278360R21C20A0MM8000/"
        assert entry.t_bookmark.title.startswith("温暖化ガス排出")
        assert entry.t_bookmark.quote.startswith("■26日")

    def test_imports_checkin(self, import_items):
        import_items(_fixture("checkin.xml"))

        entry = entry_models.TEntry.objects.get()
        assert entry.is_checkin
        assert entry.t_checkin.name == "IKEA Restaurant & Cafe (IKEAレストラン&カフェ)"
        assert entry.t_checkin.t_location == entry.t_location
        assert entry.t_location.locality == "Yokohama"
        assert (entry.t_location.point.x, entry.t_location.point.y) == (139.590671, 35.522764)
        assert [syndication.url for syndication in entry.t_syndication.all()] == [
            "https://www.swarmapp.com/user/89277993/checkin/5f6563d6a183c074f5e2e472"
        ]

    def test_adds_mapped_streams(self, import_items):
        stream = factories.Stream()
        wordpress_models.TCategory.objects.create(
            t_wordpress=factories.Wordpress(), name="Travel", nice_name="travel", m_stream=stream
        )

        import_items(_item())

        assert list(entry_models.TEntry.objects.get().t_post.streams.all()) == [stream]

    def test_imports_password_protected_post_as_private(self, import_items):
        import_items(_item(password="secret"))

        assert entry_models.TEntry.objects.get().t_post.visibility == constants.Visibility.PRIVATE

    def test_imports_scheduled_post_as_draft(self, import_items):
        import_items(_item(status="future", date="2999-01-01 00:00:00"))

        t_post = entry_models.TEntry.objects.get().t_post
        assert t_post.is_draft
        assert t_post.dt_published is None

    def test_sanitizes_content(self, import_items):
        import_items(
            _item(
                content='<p class="lead">Hello</p><script>alert(1)</script><img src="x" onerror="alert(2)">'
                '<video src="https://example.com/a.mp4" controls></video>'
            )
        )

        e_content = entry_models.TEntry.objects.get().e_content
        assert "<script" not in e_content
        assert "onerror" not in e_content
        assert '<p class="lead">Hello</p>' in e_content
        assert "<video" in e_content

    @pytest.mark.parametrize("name", ["post.xml", "replyto.xml", "bookmark.xml", "checkin.xml"])
    def test_import_again_updates_entry(self, client, import_items, name):
        """
        Given a post that has been imported, and then changed
        Expect a second import to restore its content, but keep what isn't in the export
        """
        import_items(_fixture(name))
        entry = entry_models.TEntry.objects.get()
        published_at = entry.t_post.dt_published
        e_content = entry.e_content
        syndication_urls = {syndication.url for syndication in entry.t_syndication.all()}
        entry_models.TEntry.objects.update(e_content="Changed")
        entry.t_post.visibility = constants.Visibility.UNLISTED
        entry.t_post.save()
        entry.t_syndication.create(url="https://example.com/syndicated")
        if not entry.is_checkin:
            factories.Location(t_entry=entry)

        self._post(client, wordpress_models.TWordpress.objects.get())

        entry = entry_models.TEntry.objects.get()
        assert entry.e_content == e_content
        assert entry.t_post.dt_published == published_at
        assert entry.t_post.visibility == constants.Visibility.UNLISTED
        assert {syndication.url for syndication in entry.t_syndication.all()} == {
            *syndication_urls,
            "https://example.com/syndicated",
        }
        assert entry.t_location
        assert entry.is_checkin == entry_models.TCheckin.objects.filter(t_entry=entry).exists()

    def test_import_again_updates_post_without_content(self, client, import_items):
        import_items(_item(content=""))

        self._post(client, wordpress_models.TWordpress.objects.get())

        assert entry_models.TEntry.objects.count() == 1

    def test_import_again_recreates_deleted_entry(self, client, import_items):
        import_items(_item())
        entry_models.TEntry.objects.all().delete()

        self._post(client, wordpress_models.TWordpress.objects.get())

        entry = entry_models.TEntry.objects.get()
        assert wordpress_models.TWordpressPost.objects.get().t_post == entry.t_post

    def test_reports_success(self, import_items):
        response = import_items(_item())

        assert "Imported Posts" in response.content.decode()
        assert response.context["failed_posts"] == []

    def test_reports_failed_posts(self, import_items):
        """
        Given an export with posts that can't be imported
        Expect the other posts to be imported, and the failed ones to be listed with a reason
        """
        checkin_without_location = _fixture("checkin.xml").replace("mf2_location", "other")
        broken_metadata = "<wp:meta_key>mf2_checkin</wp:meta_key><wp:meta_value>broken</wp:meta_value>"

        response = import_items(
            _item(post_id=1, date="2999-01-01 00:00:00"),
            checkin_without_location,
            _item(post_id=2, meta=broken_metadata),
            _item(post_id=3, content="Works"),
        )

        assert entry_models.TEntry.objects.get().p_summary == "Works"
        content = response.content.decode()
        assert "Imported Posts" not in content
        assert "Imported 1 of 4 posts" in content
        assert "https://example.com/?p=1" in content
        assert "The publish date can&#x27;t be in the future." in content
        assert "The check-in doesn&#x27;t have a location." in content
        assert "https://example.com/?p=2" in content
        assert "https://example.com/?p=3" not in content

    def test_reports_post_missing_from_export(self, client, user):
        client.force_login(user)
        export_file = base.ContentFile(EXPORT.format(items="").encode(), name="export.xml")
        wordpress_post = factories.WordpressPost(
            t_wordpress__export_file=export_file, guid="https://example.com/?p=<b>1</b>"
        )

        content = self._post(client, wordpress_post.t_wordpress).content.decode()

        assert "The post isn&#x27;t in the export file." in content
        assert "<b>1</b>" not in content
