from django.core import exceptions
from django.db import models

from core.models import TimestampModel


class MSiteSettings(TimestampModel):
    title = models.CharField(max_length=128, default="Tanzawa", blank=True)
    subtitle = models.CharField(max_length=128, default="", blank=True)
    theme = models.CharField(max_length=128, default="", blank=True)
    icon = models.CharField(max_length=2, blank=True, default="🏔")
    footer_snippet = models.TextField(
        blank=True,
        default=(
            '<div class="text-center">'
            '<span class="help-text">Powered by <a href="http://tanzawa.blog">'
            '<span class="mr-1">🏔</span>Tanzawa</a></span>'
            "</div>"
        ),
        help_text="Add an html snippet that will appear in the footer of your site.",
    )
    active_trip = models.ForeignKey(
        "trips.TTrip",
        blank=True,
        null=True,
        help_text="Prefills the selected trip when creating a new post.",
        on_delete=models.SET_NULL,
    )
    year_in_review_published_from = models.PositiveSmallIntegerField(
        default=0,
        help_text=(
            "The first year with a public Year in Review page. Later years are published automatically once they end. "
            "0 sets no first year. Logged-in authors can always preview any year."
        ),
    )
    year_in_review_published_through = models.PositiveSmallIntegerField(
        default=0,
        help_text=(
            "The last year with a public Year in Review page. Set it to the current year to publish before the year "
            "ends. 0 sets no last year. When both are 0, every Year in Review is private."
        ),
    )

    class Meta:
        verbose_name = "Site Settings"
        verbose_name_plural = "Site Settings"

    def clean(self) -> None:
        super().clean()
        start, end = self.year_in_review_published_from, self.year_in_review_published_through
        # Invalid input is None here, and already has its own error.
        if start and end and end < start:
            raise exceptions.ValidationError(
                {
                    "year_in_review_published_through": (
                        "This is before the first published year, so nothing would be public. "
                        "Use 0 to publish every year from the first one."
                    )
                }
            )
