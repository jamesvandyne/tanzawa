import bs4
from django import forms
from django.db import transaction
from django.utils import timezone

from application import entry as entry_app
from application.indieweb import location as indieweb_location
from application.wordpress import content as wordpress_content
from data.entry import models as entry_models
from data.indieweb import constants as indieweb_constants
from data.wordpress import models as wordpress_models
from domain.wordpress import extract
from interfaces.dashboard.entry import forms as entry_forms


class PostImportError(Exception):
    """
    A post couldn't be imported. The message explains why to the user.
    """


def import_post(
    request, wordpress_post: wordpress_models.TWordpressPost, soup: bs4.BeautifulSoup
) -> entry_models.TEntry:
    """
    Create an entry from an exported post, or update the entry if the post has been imported before.

    The dashboard's forms validate the export's data, the same as if the user had entered it.
    """
    guid = soup.find("guid", string=wordpress_post.guid)
    if not guid:
        raise PostImportError("The post isn't in the export file.")
    item = guid.parent
    entry = _get_imported_entry(wordpress_post)

    form = _get_entry_form(request, wordpress_post, item, entry)
    location_form = _get_location_form(item)
    checkin_form = _get_checkin_form(item)
    syndication_forms = [
        entry_forms.TSyndicationModelForm(data={"url": url}) for url in dict.fromkeys(extract.extract_syndication(item))
    ]
    _validate([form, location_form, checkin_form, *syndication_forms])

    location = _get_location(location_form, entry)
    if checkin_form and not location:
        raise PostImportError("The check-in doesn't have a location.")

    details = {
        "status": form.cleaned_data["m_post_status"],
        "visibility": form.cleaned_data["visibility"],
        "title": form.cleaned_data["p_name"],
        "content": form.cleaned_data["e_content"],
        "published_at": form.cleaned_data["dt_published"],
        "streams": form.cleaned_data["streams"],
        "location": location,
        "syndication_urls": _get_syndication_urls(syndication_forms, entry),
        "reply": _get_reply(form),
        "bookmark": _get_bookmark(form),
        "checkin": _get_checkin(checkin_form),
    }
    with transaction.atomic():
        if entry:
            return entry_app.update_entry(entry_id=entry.pk, **details)

        entry = entry_app.create_entry(post_kind=form.cleaned_data["m_post_kind"], author=form.p_author, **details)
        wordpress_post.t_post = entry.t_post
        wordpress_post.save()
        return entry


def _get_imported_entry(wordpress_post: wordpress_models.TWordpressPost) -> entry_models.TEntry | None:
    # Deleting an entry in the dashboard keeps its post, so there might not be an entry to update.
    return entry_models.TEntry.objects.filter(t_post=wordpress_post.t_post_id).select_related("t_post").first()


def _get_entry_form(
    request,
    wordpress_post: wordpress_models.TWordpressPost,
    item: bs4.Tag,
    entry: entry_models.TEntry | None,
) -> entry_forms.CreateStatusForm:
    form_data = {
        # Beautiful Soup reads an empty CDATA section as a space
        "p_name": item.find("title").text.strip(),
        "e_content": wordpress_content.prepare_content(request, wordpress_post, item.find("encoded").text),
        "m_post_status": extract.extract_post_status(item),
        "dt_published": _get_published_at(item, entry),
        "streams": list(
            wordpress_models.TCategory.objects.exclude(m_stream__isnull=True)
            .filter(nice_name__in=[nice_name for _, nice_name in extract.extract_categories(item)])
            .values_list("m_stream_id", flat=True)
        ),
        # The visibility might have been changed since the last import, so don't expose the post again.
        "visibility": entry.t_post.visibility if entry else extract.extract_visibility(item).value,
    }
    form_class = entry_forms.CreateArticleForm if form_data["p_name"] else entry_forms.CreateStatusForm

    reply = extract.extract_in_reply_to(item)
    bookmark = extract.extract_bookmark(item)
    if extract.extract_checkin(item):
        form_class = entry_forms.CreateCheckinForm
    elif reply:
        form_class = entry_forms.CreateReplyForm
        form_data.update({"u_in_reply_to": reply.url, **_get_linked_page_data(reply)})
    elif bookmark:
        form_class = entry_forms.CreateBookmarkForm
        form_data.update({"u_bookmark_of": bookmark.url, **_get_linked_page_data(bookmark)})

    return form_class(data=form_data, p_author=request.user)


def _get_linked_page_data(linked_page) -> dict[str, str]:
    return {
        "title": linked_page.title or linked_page.url,
        "author": linked_page.author.name if linked_page.author else "",
        "summary": linked_page.description,
    }


def _get_published_at(item: bs4.Tag, entry: entry_models.TEntry | None) -> str | None:
    published_at = extract.extract_published_date(item)
    if published_at is None and entry:
        published_at = entry.t_post.dt_published
    is_draft = extract.extract_post_status(item) == indieweb_constants.MPostStatuses.draft
    if published_at is None or (is_draft and published_at > timezone.now()):
        # Scheduled posts are imported as drafts, which can't have a future date.
        return None
    return published_at.isoformat()


def _get_location_form(item: bs4.Tag) -> entry_forms.TLocationModelForm | None:
    location = extract.extract_location(item)
    if not location:
        return None
    point = indieweb_location.location_to_pointfield_input(location["point"])
    return entry_forms.TLocationModelForm(data={**location, "point": point})


def _get_checkin_form(item: bs4.Tag) -> entry_forms.TCheckinModelForm | None:
    checkin = extract.extract_checkin(item)
    return entry_forms.TCheckinModelForm(data=checkin) if checkin else None


def _validate(post_forms: list[forms.BaseForm | None]) -> None:
    errors = [
        f"{field}: {error}"
        for form in post_forms
        if form
        for field, field_errors in form.errors.items()
        for error in field_errors
    ]
    if errors:
        raise PostImportError(" ".join(errors))


def _get_location(
    form: entry_forms.TLocationModelForm | None, entry: entry_models.TEntry | None
) -> entry_app.Location | None:
    if form:
        return entry_app.Location(
            street_address=form.cleaned_data["street_address"],
            locality=form.cleaned_data["locality"],
            region=form.cleaned_data["region"],
            country_name=form.cleaned_data["country_name"],
            postal_code=form.cleaned_data["postal_code"],
            point=form.cleaned_data["point"],
        )

    # Updating an entry without a location removes it, so keep one that was added after the last import.
    location = entry_models.TLocation.objects.filter(t_entry=entry).first() if entry else None
    if location:
        return entry_app.Location(
            street_address=location.street_address,
            locality=location.locality,
            region=location.region,
            country_name=location.country_name,
            postal_code=location.postal_code,
            point=location.point,
        )
    return None


def _get_syndication_urls(
    syndication_forms: list[entry_forms.TSyndicationModelForm], entry: entry_models.TEntry | None
) -> list[str]:
    # Updating an entry replaces its urls, so include those that were added after the last import.
    current_urls = entry.t_syndication.values_list("url", flat=True) if entry else []
    return list(dict.fromkeys([*current_urls, *(form.cleaned_data["url"] for form in syndication_forms)]))


def _get_reply(form: entry_forms.CreateStatusForm) -> entry_app.Reply | None:
    if not isinstance(form, entry_forms.CreateReplyForm):
        return None
    return entry_app.Reply(
        u_in_reply_to=form.cleaned_data["u_in_reply_to"],
        title=form.cleaned_data["title"],
        quote=form.cleaned_data["summary"],
        author=form.cleaned_data["author"],
        author_url=form.cleaned_data["author_url"],
        author_photo=form.cleaned_data["author_photo_url"],
    )


def _get_bookmark(form: entry_forms.CreateStatusForm) -> entry_app.Bookmark | None:
    if not isinstance(form, entry_forms.CreateBookmarkForm):
        return None
    return entry_app.Bookmark(
        u_bookmark_of=form.cleaned_data["u_bookmark_of"],
        title=form.cleaned_data["title"],
        quote=form.cleaned_data["summary"],
        author=form.cleaned_data["author"],
        author_url=form.cleaned_data["author_url"],
        author_photo=form.cleaned_data["author_photo_url"],
    )


def _get_checkin(form: entry_forms.TCheckinModelForm | None) -> entry_app.Checkin | None:
    if not form:
        return None
    return entry_app.Checkin(name=form.cleaned_data["name"], url=form.cleaned_data["url"])
