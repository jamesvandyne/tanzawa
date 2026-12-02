import datetime

from django.template import loader
from django.utils import timezone

from data.plugins import plugin
from tanzawa_plugin.exercise.domain.exercise import queries

# Sorts after the core stats and leaves room for other plugins either side.
SECTION_ORDER = 50


def _year_range(year: int) -> tuple[datetime.datetime, datetime.datetime]:
    """The year in the site's timezone. get_activties uses an inclusive range, so end a microsecond early."""
    tz = timezone.get_default_timezone()
    start = datetime.datetime(year, 1, 1, tzinfo=tz)
    return start, datetime.datetime(year + 1, 1, 1, tzinfo=tz) - datetime.timedelta(microseconds=1)


def _hours(seconds: int) -> str:
    return f"{seconds / 3600:,.1f}"


def build_section(year: int) -> plugin.YearInReviewSection | None:
    start, end = _year_range(year)
    count = queries.number_of_activities(start, end)
    if not count:
        return None

    stats = [
        plugin.YearInReviewStat(label="Activities", value=f"{count:,}"),
        plugin.YearInReviewStat(label="Kilometers", value=f"{queries.total_kms_for_range(start, end):,.1f}"),
        plugin.YearInReviewStat(label="Hours", value=_hours(queries.total_elapsed_time(start, end))),
    ]
    if longest := queries.longest_activity(start, end):
        stats.append(
            plugin.YearInReviewStat(
                label="Longest",
                value=f"{(longest.distance or 0) / 1000:,.1f} km",
                detail=f"{longest.name}, {timezone.localtime(longest.started_at):%B %-d}",
            )
        )

    monthly = queries.monthly_kms(start, end)
    peak = max(monthly.values()) or 1
    months = [
        {"label": datetime.date(year, month, 1).strftime("%b"), "kms": kms, "percent": round(kms / peak * 100)}
        for month, kms in monthly.items()
    ]
    html = loader.render_to_string("exercise/public/fragments/year_in_review.html", {"months": months})
    return plugin.YearInReviewSection(title="Exercise", order=SECTION_ORDER, stats=stats, html=html)
