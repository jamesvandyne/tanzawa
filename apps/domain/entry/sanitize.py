"""
Sanitize entry HTML before it is stored.

Entry content is rendered verbatim (``|safe``) on public pages, so any HTML that reaches
the database must be free of active content. Micropub clients and importers can submit
arbitrary HTML, so the content is cleaned here, at the point it enters the system, with an
allow-list that preserves Trix's figure/picture markup (including the ``data-trix-*``
attributes the attachment bookkeeping depends on).
"""

import nh3

# Tags kept in stored content: text formatting plus the Trix attachment markup.
_ALLOWED_TAGS = {
    "a",
    "abbr",
    "b",
    "blockquote",
    "br",
    "caption",
    "cite",
    "code",
    "col",
    "colgroup",
    "del",
    "div",
    "em",
    "figcaption",
    "figure",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "i",
    "img",
    "ins",
    "kbd",
    "li",
    "mark",
    "ol",
    "p",
    "picture",
    "pre",
    "q",
    "s",
    "samp",
    "small",
    "source",
    "span",
    "strong",
    "sub",
    "sup",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
    "video",
}

# Harmless global attributes. ``data-*`` and ``style`` are deliberately left out: Stimulus and
# htmx act on ``data-*``, and ``style`` can overlay the page.
_GLOBAL_ATTRIBUTES = {"class", "dir", "id", "lang", "title"}

_ALLOWED_ATTRIBUTES = {
    "a": {"href", "title", "rel", "name"},
    "code": _GLOBAL_ATTRIBUTES,
    "img": {"src", "alt", "width", "height", "loading"},
    "source": {"srcset", "src", "type", "media", "sizes"},
    # Trix stores attachment metadata (including the file URL used to reconcile
    # TFile<->TPost links) in these attributes, so they must be preserved.
    "figure": {"data-trix-attachment", "data-trix-attributes", "data-trix-content-type", "class"},
    "figcaption": {"class"},
    "span": {"class"},
    "div": {"class"},
    "p": _GLOBAL_ATTRIBUTES,
    "video": {
        "autoplay",
        "class",
        "controls",
        "height",
        "loop",
        "muted",
        "playsinline",
        "poster",
        "preload",
        "src",
        "width",
    },
}

# Only safe, non-scripting URL schemes. Notably excludes ``javascript:`` and ``data:``.
_ALLOWED_URL_SCHEMES = {"http", "https", "mailto", "tel"}


def clean(html: str) -> str:
    """Return ``html`` with scripts, event handlers and unsafe URLs removed."""
    if not html:
        return html
    return nh3.clean(
        html,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        url_schemes=_ALLOWED_URL_SCHEMES,
        link_rel=None,
    )
