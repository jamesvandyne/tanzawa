from unittest import mock

import pytest
from django.urls import reverse

from tests import factories

PAYLOAD = {
    "p_name": "Title",
    "e_content": "<div>Hello</div>",
    "syndication-TOTAL_FORMS": "0",
    "syndication-INITIAL_FORMS": "0",
    "m_post_status": "draft",
    "visibility": "1",
}


@pytest.fixture(autouse=True)
def ronkyuu():
    with mock.patch("application.indieweb.webmentions.ronkyuu") as ronkyuu_mock:
        yield ronkyuu_mock


@pytest.fixture(autouse=True)
def author(client):
    user = factories.User()
    client.force_login(user)
    return user


@pytest.mark.django_db
class TestAutosave:
    """The editor deletes its browser copy of a post only when it finds `entry-saved` on the page."""

    @pytest.mark.parametrize("url_name", ["article_create", "status_create", "status_quick"])
    def test_new_editor_is_not_marked_as_saved(self, client, author, url_name) -> None:
        url = reverse(url_name)

        content = client.get(url).content.decode()

        assert f'data-autosave-scope-value="{author.pk}:{url}"' in content
        assert 'data-autosave-bound-value="false"' in content
        assert "entry-saved" not in content

    @pytest.mark.parametrize("url_name", ["article_create", "status_create", "status_quick"])
    def test_saving_marks_the_next_page(self, client, url_name) -> None:
        response = client.post(reverse(url_name), PAYLOAD, follow=True)

        assert response.redirect_chain
        assert "entry-saved" in response.content.decode()

    def test_updating_marks_the_next_page(self, client) -> None:
        edit_url = client.post(reverse("article_create"), PAYLOAD).url
        client.get(edit_url)  # Shows the message of the first save.

        response = client.post(edit_url, PAYLOAD, follow=True)

        assert "entry-saved" in response.content.decode()

    def test_rejected_post_is_not_marked_as_saved(self, client) -> None:
        response = client.post(reverse("article_create"), {**PAYLOAD, "visibility": "invalid"})

        content = response.content.decode()
        assert response.status_code == 422
        assert 'data-autosave-bound-value="true"' in content
        assert "entry-saved" not in content
