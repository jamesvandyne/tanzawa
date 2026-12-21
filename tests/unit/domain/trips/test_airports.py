import pytest
from django.contrib.gis import geos

from domain.trips import airports

HANEDA_TERMINAL_2 = (35.5494, 139.7798)
HANEDA_TERMINAL_3 = (35.5459, 139.7680)
ODORI_PARK = (43.0606, 141.3489)


class TestGetAirportNear:
    @pytest.mark.parametrize("place", [HANEDA_TERMINAL_2, HANEDA_TERMINAL_3])
    def test_finds_the_airport_a_terminal_is_at(self, place):
        airport = airports.get_airport_near(*place)

        assert airport is not None
        assert airport.iata_code == "HND"

    def test_ignores_places_away_from_airports(self):
        assert airports.get_airport_near(*ODORI_PARK) is None

    def test_ignores_places_just_outside_the_radius(self):
        haneda = airports.get_airport_near(*HANEDA_TERMINAL_2)
        # About 3.3km north of Haneda's listed position.
        assert airports.get_airport_near(haneda.latitude + 0.03, haneda.longitude) is None

    def test_finds_airports_in_a_neighbouring_grid_cell(self):
        # Haneda is listed at 139.787° longitude; this place is 19km east, across 140°,
        # and further than that from Narita.
        airport = airports.get_airport_near(35.5497, 140.0001, radius_km=25)

        assert airport is not None
        assert airport.iata_code == "HND"


@pytest.mark.django_db
class TestGetAirportCodesForPosts:
    def _post_at(self, factory, latitude, longitude):
        entry = factory.StatusEntry()
        factory.Location(t_entry=entry, point=geos.Point(longitude, latitude))
        return entry.t_post

    def test_keys_airport_codes_by_post_id(self, factory):
        at_haneda = self._post_at(factory, *HANEDA_TERMINAL_2)
        in_sapporo = self._post_at(factory, *ODORI_PARK)
        without_location = factory.StatusEntry().t_post

        codes = airports.get_airport_codes_for_posts([at_haneda, in_sapporo, without_location])

        assert codes == {at_haneda.id: "HND"}
