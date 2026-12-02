from django.db import models

from core.models import TimestampModel


class MYearInReview(TimestampModel):
    """
    Per-year options for the Year in Review page. A year without a row uses the defaults.
    """

    year = models.PositiveSmallIntegerField(unique=True)
    start_name = models.CharField(
        max_length=128,
        default="Haneda Airport",
        help_text="Where trips start. The furthest check-in is measured, and its flight arc drawn, from here.",
    )
    start_latitude = models.FloatField(default=35.5494)
    start_longitude = models.FloatField(default=139.7798)

    class Meta:
        db_table = "m_year_in_review"
        verbose_name = "Year in Review"
        verbose_name_plural = "Year in Review"
        ordering = ["-year"]

    def __str__(self) -> str:
        return f"{self.year}: from {self.start_name}"
