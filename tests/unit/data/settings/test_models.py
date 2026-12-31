import pytest
from django.core import exceptions

from data.settings import models


class TestYearInReviewYears:
    @pytest.mark.parametrize("first, last", [(0, 0), (0, 2025), (2026, 0), (2026, 2026), (2025, 2026)])
    def test_valid(self, first, last):
        models.MSiteSettings(year_in_review_published_from=first, year_in_review_published_through=last).clean()

    def test_last_year_before_first(self):
        settings = models.MSiteSettings(year_in_review_published_from=2026, year_in_review_published_through=2025)

        with pytest.raises(exceptions.ValidationError) as error:
            settings.clean()

        assert "year_in_review_published_through" in error.value.message_dict
