GIF = "image/gif"
APNG = "image/apng"
PNG = "image/png"
JPEG = "image/jpeg"
WEBP = "image/webp"
SVG = "image/svg+xml"
BMP = "image/bmp"
ICO = "image/x-icon"
TIFF = "image/tiff"
PDF = "application/pdf"

PICTURE_FORMATS = {
    GIF: [APNG],
    PNG: [WEBP],
    JPEG: [WEBP],
    WEBP: [WEBP],
    SVG: [SVG],
    BMP: [JPEG, WEBP],
    ICO: [JPEG, WEBP],
    TIFF: [JPEG, WEBP],
    PDF: [WEBP],
}

# Sizes (longest edge, px) that the media endpoint is allowed to generate on demand.
# Anonymous visitors control the requested size, so limit it to the set the templates
# actually use; any other size serves the original rather than creating a new variant,
# which prevents an attacker from filling the disk with arbitrary resized copies.
ALLOWED_IMAGE_SIZES = {128, 208, 256, 320, 416, 600, 640}

# MIME types that are safe to serve inline. Anything else (e.g. text/html, SVG with
# scripts, arbitrary application/*) is sent as an attachment so it cannot execute in the
# site's origin when its URL is opened directly.
INLINE_SAFE_MIME_TYPES = frozenset({GIF, APNG, PNG, JPEG, WEBP, BMP, ICO, TIFF, PDF})
