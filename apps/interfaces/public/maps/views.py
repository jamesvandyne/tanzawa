import datetime
import itertools

from django.shortcuts import render
from django.utils import timezone

from core.constants import Visibility
from data.indieweb.constants import MPostKinds, MPostStatuses
from data.post.models import TPost
from domain.files import queries as file_queries
from domain.posts import queries as post_queries

# Any leap year works; it lets Feb 29 be a valid "on this day" date.
_LEAP_YEAR = 2000


def maps_index(request):
    context = {
        "today": timezone.localdate(),
        "stats": post_queries.get_checkin_stats(request.user),
        "latest_photo_city": file_queries.get_latest_photo_city(request.user),
        "selected": ["maps"],
        "title": "Maps",
    }
    return render(request, "public/maps/index.html", context=context)


def cluster_map(request):
    posts = TPost.objects.visible_for_user(request.user.id).filter(
        m_post_status__key=MPostStatuses.published, m_post_kind__key=MPostKinds.checkin
    )
    if not request.user.is_authenticated:
        posts = posts.exclude(visibility=Visibility.UNLISTED)
    posts = posts.values("uuid", "ref_t_entry__t_checkin__name", "ref_t_entry__t_location__point")
    context = {"t_posts": posts, "selected": ["maps"], "title": "Checkin Cluster Map"}
    return render(request, "public/maps/cluster.html", context=context)


def _parse_month_day(value: str | None) -> datetime.date:
    """Parse ?date=MM-DD into a date in a leap year, falling back to today (local time)."""
    if value:
        try:
            return datetime.datetime.strptime(f"{_LEAP_YEAR}-{value}", "%Y-%m-%d").date()
        except ValueError:
            pass
    today = timezone.localdate()
    return datetime.date(_LEAP_YEAR, today.month, today.day)


def on_this_day_map(request):
    day = _parse_month_day(request.GET.get("date"))
    this_year = timezone.localdate().year
    posts = post_queries.get_checkins_on_day(request.user, month=day.month, day=day.day)

    years = []
    for year, year_posts in itertools.groupby(posts, key=lambda p: timezone.localtime(p.dt_published).year):
        years.append({"year": year, "years_ago": this_year - year, "t_posts": list(year_posts)})
    years.reverse()  # newest year first in the list; posts within a year stay in time order

    context = {
        "years": years,
        "day": day,
        "date_key": day.strftime("%m-%d"),
        "previous_date": (day - datetime.timedelta(days=1)).strftime("%m-%d"),
        "next_date": (day + datetime.timedelta(days=1)).strftime("%m-%d"),
        "selected": ["maps"],
        "title": f"On This Day: {day:%B} {day.day}",
    }
    return render(request, "public/maps/on_this_day.html", context=context)


def photo_map(request):
    context = {
        "photos": file_queries.get_photos_with_location(request.user),
        "selected": ["maps"],
        "title": "Photo Map",
    }
    return render(request, "public/maps/photos.html", context=context)
