from django.contrib import admin

from data.wrapped import models


class MYearInReviewAdmin(admin.ModelAdmin):
    list_display = ("year", "start_name", "start_latitude", "start_longitude")


admin.site.register(models.MYearInReview, MYearInReviewAdmin)
