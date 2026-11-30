from dataclasses import dataclass

from django.contrib.auth import models as auth_models
from django.contrib.gis.geos import Point
from django.db.models import OuterRef, Prefetch, Q, QuerySet, Subquery
from PIL import Image, UnidentifiedImageError

from core.constants import Visibility
from data.files import constants as file_constants
from data.files import models as file_models
from data.indieweb.constants import MPostStatuses
from data.post import models as post_models


def get_public_photos(limit: int = 10) -> QuerySet[file_models.TFile]:
    """
    Return a queryset of photos attached to at least one public post, newest post first.

    A photo attached to several public posts appears once, at its newest post.
    """
    public_posts = post_models.TPost.objects.published().filter(visibility=Visibility.PUBLIC, files=OuterRef("pk"))
    qs = (
        file_models.TFile.objects.filter(mime_type__startswith="image")
        .annotate(latest_published=Subquery(public_posts.order_by("-dt_published").values("dt_published")[:1]))
        .filter(latest_published__isnull=False)
        .order_by("-latest_published", "-pk")
    )
    return qs[:limit]


@dataclass(frozen=True)
class PhotoPin:
    t_file: file_models.TFile
    t_post: post_models.TPost
    point: Point

    @property
    def caption(self) -> str:
        t_entry = self.t_post.ref_t_entry
        t_checkin = getattr(t_entry, "t_checkin", None)
        return (t_checkin.name if t_checkin else "") or t_entry.p_name or t_entry.t_location.summary


def _visible_posts_with_photo_location(
    user: auth_models.User | auth_models.AnonymousUser | None,
) -> QuerySet[post_models.TPost]:
    """
    Published posts with a photo and a location that the user may see, newest first.
    """
    user_id = user.id if user and user.is_authenticated else None
    posts = post_models.TPost.objects.visible_for_user(user_id=user_id).filter(
        m_post_status__key=MPostStatuses.published,
        ref_t_entry__t_location__isnull=False,
        files__mime_type__startswith="image",
    )
    if not user_id:
        posts = posts.exclude(visibility=Visibility.UNLISTED)
    return (
        posts.distinct().select_related("ref_t_entry__t_location", "ref_t_entry__t_checkin").order_by("-dt_published")
    )


def get_latest_photo_city(user: auth_models.User | auth_models.AnonymousUser | None) -> str:
    """
    Return the city of the newest photo on the photo map, or the closest wider area if it has no city.
    """
    t_post = _visible_posts_with_photo_location(user).first()
    if t_post is None:
        return ""
    t_location = t_post.ref_t_entry.t_location
    return t_location.locality or t_location.region or t_location.country_name


def get_photos_with_location(user: auth_models.User | auth_models.AnonymousUser | None) -> list[PhotoPin]:
    """
    Return photos from posts the user may see that have a location, newest post first.

    A photo is placed at its post's location, which is already public. The photo's own
    EXIF GPS (TFile.point) is deliberately not used: it is stripped from served files.
    A photo attached to several posts appears once, at its newest post.
    """
    posts = _visible_posts_with_photo_location(user).prefetch_related(
        Prefetch(
            "files",
            queryset=file_models.TFile.objects.filter(mime_type__startswith="image").order_by("tfilepost__id"),
        )
    )

    seen: set[int] = set()
    pins = []
    for t_post in posts:
        for t_file in t_post.files.all():
            if t_file.pk in seen:
                continue
            seen.add(t_file.pk)
            pins.append(PhotoPin(t_file=t_file, t_post=t_post, point=t_post.ref_t_entry.t_location.point))
    return pins


def get_representative_image(post: post_models.TPost) -> file_models.TFile | None:
    """
    Return the first image in a post that's used as the representative image.
    """
    return post.files.filter(mime_type__startswith="image").first()


@dataclass(frozen=True)
class Size:
    width: int
    height: int


def get_size_for_file(t_file: file_models.TFile) -> Size:
    """
    Return the size for a given file.
    """
    try:
        with Image.open(t_file.file) as image:
            return Size(width=image.width, height=image.height)
    except UnidentifiedImageError:
        # Return a fixed size if case we upload a PDF or some non-Image file.
        return Size(width=600, height=600)


def can_process_file(mime_type: str | None) -> bool:
    """
    Return if we can process a mime type or not.
    """
    return mime_type in file_constants.PICTURE_FORMATS.keys()


def get_processed_file(
    t_file: file_models.TFile, mime_type: str | None = None, longest_edge: int | None = None
) -> file_models.TFormattedImage | None:
    """
    Get a pre-processed file (thumbnail etc..) for a given file.
    """
    qs = t_file.ref_t_formatted_image.all()
    if mime_type:
        qs = qs.filter(mime_type=mime_type)
    if longest_edge:
        qs = qs.filter(Q(width=longest_edge) | Q(height=longest_edge))
    else:
        # Ensure we do not return a thumbnail sized photo when requesting the original without a
        # specified size as it causes photos to become blurry.
        original_size = get_size_for_file(t_file)
        qs = qs.filter(
            Q(width=original_size.width)
            | Q(width=original_size.height)
            | Q(height=original_size.height)
            | Q(height=original_size.width)
        )
    return qs.first()


def get_image_url(request, t_file: file_models.TFile) -> str:
    img_url = request.build_absolute_uri(t_file.get_absolute_url())
    return img_url
