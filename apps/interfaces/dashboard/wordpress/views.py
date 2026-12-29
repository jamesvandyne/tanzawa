import logging
from pathlib import Path

from bs4 import BeautifulSoup
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.generic import CreateView, ListView

from data.wordpress.models import TCategory, TPostKind, TWordpress, TWordpressAttachment
from domain.images.images import bytes_as_upload_image
from domain.indieweb.utils import download_image
from interfaces.dashboard.wordpress import importer
from interfaces.dashboard.wordpress.forms import (
    TCategoryModelForm,
    TPostKindModelForm,
    WordpressUploadForm,
)
from interfaces.public.files.forms import MediaUploadForm

logger = logging.getLogger(__name__)


@method_decorator(login_required, name="dispatch")
class TWordpressListView(ListView):
    model = TWordpress
    allow_empty = False

    def get(self, request, *args, **kwargs):
        try:
            return super().get(request, *args, **kwargs)
        except Http404:
            return redirect("wordpress:t_wordpress_create")


@method_decorator(login_required, name="dispatch")
class TWordpressCreate(CreateView):
    form_class = WordpressUploadForm
    template_name = "wordpress/wordpress_create.html"

    def get_success_url(self):
        return reverse("wordpress:t_category_mapping", args=[self.object.pk])


@login_required
def category_mappings(request, pk):
    t_wordpress = get_object_or_404(TWordpress, pk=pk)
    TCategoryModelFormSet = forms.inlineformset_factory(TWordpress, TCategory, form=TCategoryModelForm, extra=0)
    formset = TCategoryModelFormSet(request.POST or None, instance=t_wordpress)
    if request.method == "POST" and formset.is_valid():
        formset.save()
        messages.success(request, "Updated Category Mapping")
        return redirect("wordpress:t_wordpress_list")
    context = {
        "t_wordpress": t_wordpress,
        "formset": formset,
    }
    return render(request, "wordpress/tcategory_mapping.html", context=context)


@login_required
def post_kind_mappings(request, pk):
    t_wordpress = get_object_or_404(TWordpress, pk=pk)
    TPostKindModelFormSet = forms.inlineformset_factory(TWordpress, TPostKind, form=TPostKindModelForm, extra=0)
    formset = TPostKindModelFormSet(request.POST or None, instance=t_wordpress)
    if request.method == "POST" and formset.is_valid():
        formset.save()
        messages.success(request, "Updated Post Kind Mapping")
        return redirect("wordpress:t_wordpress_list")
    context = {
        "t_wordpress": t_wordpress,
        "formset": formset,
    }
    return render(request, "wordpress/tpostkind_mapping.html", context=context)


@login_required
def t_wordpress_attachments(request, pk):
    t_wordpress = get_object_or_404(TWordpress, pk=pk)
    context = {
        "t_wordpress": t_wordpress,
        "attachment_count": t_wordpress.ref_t_wordpress_attachment.count(),
        "imported": t_wordpress.ref_t_wordpress_attachment.filter(t_file__isnull=False).select_related("t_file"),
        "object_list": t_wordpress.ref_t_wordpress_attachment.filter(t_file__isnull=True),
    }
    return render(request, "wordpress/twordpressattachment_list.html", context=context)


@login_required
def import_attachment(request, uuid):
    t_attachment = get_object_or_404(TWordpressAttachment, uuid=uuid)
    if t_attachment.t_file:
        return JsonResponse(status=400, data={"error": "already_imported"})
    data_image = download_image(t_attachment.guid)
    filename = Path(t_attachment.guid).name
    upload_image, _, _ = bytes_as_upload_image(data_image.image_data, data_image.mime_type, filename)
    form = MediaUploadForm(files={"file": upload_image})
    if form.is_valid():
        t_file = form.save()
        t_attachment.t_file = t_file
        t_attachment.save()
        response = HttpResponse(status=201)
        response["Location"] = request.build_absolute_uri(t_file.get_absolute_url())
    return render(
        request,
        "wordpress/_attachment.html",
        context={
            "t_wordpress_attachment": t_attachment,
            "img_src": t_attachment.t_file.get_absolute_url(),
        },
    )


@login_required
def import_posts(request, pk):
    t_wordpress = get_object_or_404(TWordpress, pk=pk)
    context = {
        "t_wordpress": t_wordpress,
        "unimported_attachments": t_wordpress.ref_t_wordpress_attachment.filter(t_file__isnull=True).exists(),
        "category_map": t_wordpress.ref_t_category.filter(m_stream__isnull=False).exists(),
        "postkind_map": t_wordpress.ref_t_post_kind.filter(m_post_kind__isnull=False).exists(),
    }
    if request.method == "POST":
        failed_posts = _import_posts(request, t_wordpress)
        context["failed_posts"] = failed_posts
        if failed_posts:
            post_count = t_wordpress.ref_t_wordpress_post.count()
            messages.error(request, f"Imported {post_count - len(failed_posts)} of {post_count} posts.")
        else:
            messages.success(request, "Imported Posts 🎉")
    return render(request, "wordpress/import_posts.html", context=context)


def _import_posts(request, t_wordpress: TWordpress) -> list[dict[str, str]]:
    """
    Import every post in the export. Returns the posts that failed, and why.
    """
    soup = BeautifulSoup(t_wordpress.export_file.read(), "xml")
    failed_posts = []
    for t_wordpress_post in t_wordpress.ref_t_wordpress_post.all():
        try:
            importer.import_post(request, t_wordpress_post, soup)
        except importer.PostImportError as e:
            reason = str(e)
        except Exception:
            # Exports hold data from many plugins. One bad post shouldn't stop the others from being imported.
            logger.exception("Unable to import t_wordpress_post.uuid=%s", t_wordpress_post.uuid)
            reason = "Something unexpected went wrong. See the server's log for details."
        else:
            continue
        failed_posts.append({"guid": t_wordpress_post.guid, "reason": reason})
    return failed_posts
