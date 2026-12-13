import datetime

import pytest
from django.conf import settings
from django.urls import reverse

LOGGED_IN_AT = datetime.datetime(2026, 1, 1, 12, tzinfo=datetime.UTC)
SESSION_AGE = datetime.timedelta(seconds=settings.SESSION_COOKIE_AGE)


@pytest.mark.django_db
class TestSessionExpiry:
    @pytest.fixture(autouse=True)
    def frozen_now(self, time_machine):
        time_machine.move_to(LOGGED_IN_AT, tick=False)

    @pytest.fixture(autouse=True)
    def logged_in(self, frozen_now, client, factory):
        client.force_login(factory.User())

    def test_activity_extends_the_session(self, client, time_machine) -> None:
        """
        Given: An author who keeps using the dashboard
        Expect: They stay logged in past the session age counted from their login
        """
        time_machine.move_to(LOGGED_IN_AT + SESSION_AGE * 0.75, tick=False)
        assert client.get(reverse("status_create")).status_code == 200

        time_machine.move_to(LOGGED_IN_AT + SESSION_AGE * 1.5, tick=False)
        assert client.get(reverse("status_create")).status_code == 200

    def test_inactivity_ends_the_session(self, client, time_machine) -> None:
        """
        Given: An author who hasn't visited for longer than the session age
        Expect: They need to log in again
        """
        time_machine.move_to(LOGGED_IN_AT + SESSION_AGE * 1.1, tick=False)

        response = client.get(reverse("status_create"))

        assert response.status_code == 302
        assert response.url.startswith(reverse("login"))
