import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestMapsIndex:
    def test_links_to_each_map(self, client):
        response = client.get(reverse("public:maps"))

        content = response.content.decode()
        assert response.status_code == 200
        assert reverse("public:on_this_day_map") in content
        assert reverse("public:cluster_map") in content

    def test_nav_points_to_maps_index(self, client):
        response = client.get(reverse("public:cluster_map"))

        assert f'href="{reverse("public:maps")}"' in response.content.decode()
