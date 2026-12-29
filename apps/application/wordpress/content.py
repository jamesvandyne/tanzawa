import logging

import bs4
from django.template import defaultfilters

from data.wordpress import models as wordpress_models
from domain.indieweb import utils as indieweb_utils
from domain.wordpress import extract

logger = logging.getLogger(__name__)


def prepare_content(request, wordpress_post: wordpress_models.TWordpressPost, content: str) -> str:
    """
    Convert the content of an exported post to entry content, that uses the imported copy of each attachment.
    """
    content = _replace_images(request, wordpress_post, content)
    content = _append_attachments(request, wordpress_post, content)
    return defaultfilters.linebreaks_filter(defaultfilters.safe(content))


def _replace_images(request, wordpress_post: wordpress_models.TWordpressPost, content: str) -> str:
    soup = bs4.BeautifulSoup(content, "html.parser")
    for image in extract.extract_images(soup, wordpress_post.t_wordpress.base_site_url):
        image_url = image["src"].replace("-scaled", "").replace("https://micro.blog/photos/200/", "")
        attachment = (
            wordpress_models.TWordpressAttachment.objects.filter(
                t_wordpress_id=wordpress_post.t_wordpress_id,
                guid__startswith=image_url,
                t_file__isnull=False,
            )
            .select_related("t_file")
            .first()
        )
        if attachment:
            tag = bs4.BeautifulSoup(indieweb_utils.render_attachment(request, attachment.t_file), "html.parser")
            if image.parent and image.parent.name == "a":
                image.parent.replace_with(tag)
            else:
                image.replace_with(tag)
        else:
            logger.info(
                "%s has no imported attachment, is possibly a dead url t_wordpress_post.uuid=%s",
                image_url,
                wordpress_post.uuid,
            )
    return str(soup)


def _append_attachments(request, wordpress_post: wordpress_models.TWordpressPost, content: str) -> str:
    if wordpress_post.path == "/":
        return content

    for attachment in wordpress_models.TWordpressAttachment.objects.filter(link__contains=wordpress_post.path):
        if not attachment.t_file:
            continue
        if str(attachment.t_file.uuid) in content:
            # File was already inserted into the post when replacing images. Skip.
            continue

        if attachment.t_file.mime_type.startswith("video"):
            content = content.replace(
                attachment.guid,
                request.build_absolute_uri(attachment.t_file.get_absolute_url()),
            )
        else:
            content += indieweb_utils.render_attachment(request, attachment.t_file)
    return content
