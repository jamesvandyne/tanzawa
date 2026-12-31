from django import template
from django.urls import reverse

from domain.wrapped import queries as wrapped_queries

register = template.Library()


@register.simple_tag(takes_context=True)
def abs_url(context, view_name, *args, **kwargs):
    return context["request"].build_absolute_uri(reverse(view_name, args=args, kwargs=kwargs))


@register.simple_tag
def has_public_year_in_review() -> bool:
    return wrapped_queries.has_public_years()


@register.filter
def as_abs_url(path, request):
    return request.build_absolute_uri(path)
