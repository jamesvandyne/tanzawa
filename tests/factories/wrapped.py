import factory

from data.wrapped import models


class YearInReview(factory.django.DjangoModelFactory):
    class Meta:
        model = models.MYearInReview
