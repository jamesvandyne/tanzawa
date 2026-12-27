from django.http import (
    FileResponse,
    HttpResponse,
    HttpResponseForbidden,
    HttpResponseNotAllowed,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import csrf_exempt

from data.files import constants as file_constants
from data.files import models as file_models
from domain.files import operations as file_ops

from .forms import MediaUploadForm


@csrf_exempt
def micropub_media(request):
    """
    Micropub Media Endpoint
    """
    if not request.user.is_authenticated:
        return HttpResponseForbidden()

    if request.method == "POST":
        form = MediaUploadForm(request.POST, request.FILES)
        if form.is_valid():
            t_file = form.save()
            response = HttpResponse(status=201)
            response["Location"] = request.build_absolute_uri(t_file.get_absolute_url())
            return response
        return JsonResponse(
            status=400,
            data={"error": "invalid_request", "errors": form.errors.as_json()},
        )
    return HttpResponseNotAllowed(["POST"])


def _requested_size(raw: str | None) -> int | None:
    """Parse the ?s= size, ignoring anything that isn't an allowed size."""
    if not raw:
        return None
    try:
        size = int(raw)
    except (TypeError, ValueError):
        return None
    return size if size in file_constants.ALLOWED_IMAGE_SIZES else None


def _requested_format(raw: str | None, default: str) -> str:
    """Parse the ?f= target format, ignoring formats we don't knowingly process."""
    if raw and raw in file_constants.PICTURE_FORMATS:
        return raw
    return default


def get_media(request, uuid):
    t_file: file_models.TFile = get_object_or_404(file_models.TFile, uuid=uuid)
    as_attachment = request.GET.get("content-disposition", "inline") == "attachment"
    file_format = _requested_format(request.GET.get("f"), t_file.mime_type)
    size = _requested_size(request.GET.get("s"))

    return_file = file_ops.get_file(t_file, file_format, size)

    # Only well-known image types are served inline; everything else (HTML, SVG, other
    # uploads) is forced to download so it cannot run script in the site's origin when its
    # URL is opened directly. Embedding via <img> is unaffected by the disposition.
    if return_file.mime_type not in file_constants.INLINE_SAFE_MIME_TYPES:
        as_attachment = True

    # Ensure we always return the entire file, despite potential processing.
    return_file.file.seek(0)
    response = FileResponse(
        return_file.file,
        return_file.mime_type,
        filename=return_file.filename,
        as_attachment=as_attachment,
    )
    # Defence in depth: even when the file is served inline, forbid any active content
    # (scripts in an SVG/HTML that slipped through) from executing.
    response["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
    return response


def get_media_modal(request, uuid):
    t_file: file_models.TFile = get_object_or_404(file_models.TFile, uuid=uuid)
    return render(request, "public/files/modal.html", {"t_file": t_file})
