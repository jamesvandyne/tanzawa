import dataclasses

from django import http
from django.shortcuts import render

from application.wrapped import year_in_review as year_in_review_app
from domain.wrapped import queries


def _furthest_map(review: year_in_review_app.YearInReview) -> dict | None:
    furthest = review.core.furthest_checkin
    if furthest is None:
        return None
    return {"arc": furthest.arc, "start": {"name": furthest.start.name}, "end": {"name": furthest.name}}


def index(request: http.HttpRequest) -> http.HttpResponse:
    user_id = request.user.id if request.user.is_authenticated else None
    context = {
        "years": queries.published_years(user_id),
        "selected": ["wrapped"],
        "title": "Year in Review",
    }
    return render(request, "public/wrapped/index.html", context=context)


def year_in_review(request: http.HttpRequest, year: int) -> http.HttpResponse:
    # Logged-in authors can preview any year; visitors only see published years.
    if not request.user.is_authenticated and not queries.is_year_public(year):
        raise http.Http404("Year in Review is not published for this year")
    user_id = request.user.id if request.user.is_authenticated else None
    review = year_in_review_app.build_year_in_review(year, user_id, request)
    if review.is_empty:
        raise http.Http404("Nothing was posted this year")
    context = {
        "review": review,
        "furthest_map": _furthest_map(review),
        "checkin_map": {"points": [dataclasses.asdict(point) for point in review.core.checkin_map_points]},
        "is_preview": not queries.is_year_public(year),
        "selected": ["wrapped"],
        "title": f"{year} in Review",
    }
    return render(request, "public/wrapped/year_in_review.html", context=context)
