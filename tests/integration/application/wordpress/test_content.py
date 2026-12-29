import pytest

from application.wordpress import content as wordpress_content
from tests import factories


@pytest.mark.django_db
class TestPrepareContent:
    @pytest.fixture(autouse=True)
    def media_root(self, settings, tmp_path):
        settings.MEDIA_ROOT = str(tmp_path)

    @pytest.fixture
    def request_(self, rf):
        return rf.get("/", SERVER_NAME="localhost")

    def test_links_video_to_imported_file(self, request_):
        """
        Given a post with a video that has been imported
        Expect its url to be rewritten to the imported file
        """
        wordpress_post = factories.WordpressPost()
        video = factories.File(filename="a.mp4", mime_type="video/mp4")
        factories.WordpressAttachment(
            t_wordpress=wordpress_post.t_wordpress,
            guid="https://example.com/uploads/a.mp4",
            link=f"https://example.com{wordpress_post.path}a/",
            t_file=video,
        )

        content = wordpress_content.prepare_content(
            request_, wordpress_post, '<video src="https://example.com/uploads/a.mp4"></video>'
        )

        assert f'src="http://localhost{video.get_absolute_url()}"' in content
        assert "example.com" not in content

    def test_keeps_image_that_is_not_imported(self, request_):
        """
        Given a post with an image whose attachment hasn't been imported yet
        Expect the original image to be kept
        """
        wordpress_post = factories.WordpressPost()
        factories.WordpressAttachment(
            t_wordpress=wordpress_post.t_wordpress, guid="https://example.com/uploads/a.jpg", t_file=None
        )

        content = wordpress_content.prepare_content(
            request_, wordpress_post, '<img src="https://example.com/uploads/a.jpg"/>'
        )

        assert content == '<p><img src="https://example.com/uploads/a.jpg"/></p>'
