import datetime

import pytest
from django.urls import reverse

from core import constants


@pytest.mark.django_db
class TestYearInReviewView:
    @pytest.fixture(autouse=True)
    def frozen_now(self, time_machine):
        time_machine.move_to(datetime.datetime(2026, 6, 1, tzinfo=datetime.UTC), tick=False)

    @pytest.fixture
    def url(self):
        return reverse("public:year_in_review", args=[2025])

    @pytest.fixture
    def author(self, factory):
        return factory.User()

    @pytest.fixture
    def posts(self, factory, author):
        factory.StatusEntry(
            e_content="<p>public words here</p>",
            t_post__p_author=author,
            t_post__dt_published=datetime.datetime(2025, 3, 1, tzinfo=datetime.UTC),
        )
        factory.StatusEntry(
            e_content="<p>private</p>",
            t_post__p_author=author,
            t_post__dt_published=datetime.datetime(2025, 4, 1, tzinfo=datetime.UTC),
            t_post__visibility=constants.Visibility.PRIVATE,
        )

    def test_unpublished_year_is_404(self, client, url, posts, factory):
        factory.Settings(year_in_review_published_through=2024)

        assert client.get(url).status_code == 404

    def test_year_before_first_published_is_404(self, client, url, posts, factory):
        factory.Settings(year_in_review_published_from=2026)

        assert client.get(url).status_code == 404

    def test_no_setting_is_404(self, client, url, posts):
        assert client.get(url).status_code == 404

    def test_published_year(self, client, url, posts, factory):
        factory.Settings(year_in_review_published_through=2025)

        response = client.get(url)

        assert response.status_code == 200
        review = response.context["review"]
        assert review.core.total_posts == 1
        assert review.core.total_words == 3
        assert response.context["is_preview"] is False

    def test_author_can_preview_unpublished_year(self, client, url, posts, author):
        client.force_login(author)

        response = client.get(url)

        assert response.status_code == 200
        assert response.context["review"].core.total_posts == 2
        assert response.context["is_preview"] is True
        assert b"Preview" in response.content

    def test_empty_year_is_404(self, client, factory):
        factory.Settings(year_in_review_published_through=2025)

        assert client.get(reverse("public:year_in_review", args=[2025])).status_code == 404

    def test_renders_checkin_cards(self, client, url, factory, author):
        factory.Settings(year_in_review_published_through=2025)
        for day in (1, 8):
            factory.CheckinEntry(
                t_post__p_author=author,
                t_post__dt_published=datetime.datetime(2025, 3, day, 12, tzinfo=datetime.UTC),
            )

        response = client.get(url)

        assert response.status_code == 200
        assert b"Your regular" in response.content
        assert b"Favorite day out" in response.content


@pytest.mark.django_db
class TestYearInReviewIndex:
    @pytest.fixture(autouse=True)
    def frozen_now(self, time_machine):
        time_machine.move_to(datetime.datetime(2026, 6, 1, tzinfo=datetime.UTC), tick=False)

    def test_lists_published_years(self, client, factory):
        factory.Settings(year_in_review_published_through=2025)
        for year in (2024, 2025, 2026):
            factory.StatusEntry(t_post__dt_published=datetime.datetime(year, 3, 1, tzinfo=datetime.UTC))

        response = client.get(reverse("public:wrapped"))

        assert response.status_code == 200
        assert [year.year for year in response.context["years"]] == [2025, 2024]
        assert reverse("public:year_in_review", args=[2025]).encode() in response.content
        assert reverse("public:year_in_review", args=[2026]).encode() not in response.content

    def test_nothing_published(self, client):
        response = client.get(reverse("public:wrapped"))

        assert response.status_code == 200
        assert b"Nothing here yet" in response.content


@pytest.mark.django_db
class TestWrappedNav:
    def test_shown_once_a_year_is_published(self, client, factory):
        factory.Settings(year_in_review_published_through=2025)

        response = client.get(reverse("public:maps"))

        assert f'href="{reverse("public:wrapped")}"' in response.content.decode()

    def test_hidden_until_the_first_year_ends(self, client, factory, time_machine):
        factory.Settings(year_in_review_published_from=2026)
        link = f'href="{reverse("public:wrapped")}"'

        time_machine.move_to(datetime.datetime(2026, 6, 1, tzinfo=datetime.UTC), tick=False)
        assert link not in client.get(reverse("public:maps")).content.decode()

        time_machine.move_to(datetime.datetime(2027, 1, 2, tzinfo=datetime.UTC), tick=False)
        assert link in client.get(reverse("public:maps")).content.decode()

    def test_hidden_until_a_year_is_published(self, client):
        response = client.get(reverse("public:maps"))

        assert f'href="{reverse("public:wrapped")}"' not in response.content.decode()


@pytest.mark.django_db
class TestHomeBanner:
    @pytest.fixture
    def published(self, factory):
        factory.Settings(year_in_review_published_through=2025)
        factory.StatusEntry(t_post__dt_published=datetime.datetime(2025, 3, 1, tzinfo=datetime.UTC))

    def test_shown_in_january(self, client, published, time_machine):
        time_machine.move_to(datetime.datetime(2026, 1, 10, tzinfo=datetime.UTC), tick=False)

        response = client.get(reverse("public:home"))

        assert "2025 in Review is here" in response.content.decode()
        assert f'href="{reverse("public:year_in_review", args=[2025])}"' in response.content.decode()

    def test_hidden_after_january(self, client, published, time_machine):
        time_machine.move_to(datetime.datetime(2026, 2, 10, tzinfo=datetime.UTC), tick=False)

        response = client.get(reverse("public:home"))

        assert "in Review is here" not in response.content.decode()
