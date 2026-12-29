"""Tests for search profiles and per-profile filtering."""

from __future__ import annotations

from pathlib import Path

from distance_lookup import DistanceLookup, filter_dogs_by_drive
from filters import breed_size, parse_age_months
from searches import (
    Search,
    load_cached_urls,
    load_searches,
    save_cached_dogs,
)
from sites.base import Dog


def _dog(**kwargs) -> Dog:
    defaults = dict(
        name="Bella",
        age="6 Months",
        gender="Female",
        breed="Labrador Retriever",
        url="https://example.org/bella",
        location="Cardiff",
    )
    defaults.update(kwargs)
    return Dog(**defaults)


class TestAgeParsing:
    def test_senior_label_counts_as_old(self):
        assert parse_age_months("Senior") == 120
        assert parse_age_months("unknown") is None


class TestBreedSize:
    def test_blank_and_unknown_are_unclassified(self):
        assert breed_size("") is None
        assert breed_size("Unknown") is None
        assert breed_size("Mixed Breed") is None
        assert breed_size("Crossbreed") is None

    def test_specific_breed_beats_generic_keyword(self):
        assert breed_size("French Bulldog Cross") == "small"
        assert breed_size("Staffordshire Bull Terrier") == "medium"
        assert breed_size("Miniature Schnauzer") == "small"
        assert breed_size("Shetland Sheepdog") == "small"

    def test_longest_keyword_wins(self):
        assert breed_size("Mastiff Cross") == "giant"
        assert breed_size("German Shepherd Dog, Crossbreed - Medium Cross") == "large"

    def test_tie_prefers_the_smaller_breed(self):
        # "bichon" and "poodle" are the same length; the cross is small.
        assert breed_size("Bichon Frise x Poodle") == "small"

    def test_case_insensitive(self):
        assert breed_size("labrador RETRIEVER") == "large"

    def test_sighthounds_and_collie_crosses_are_medium(self):
        assert breed_size("Lurcher") == "medium"
        assert breed_size("Whippet Cross") == "medium"
        assert breed_size("Collie Cross") == "medium"
        assert breed_size("Rough Collie") == "large"


class TestLoadSearches:
    def test_primary_only(self):
        searches = load_searches({"EMAIL": "me@example.com"})
        assert len(searches) == 1
        search = searches[0]
        assert search.name == "main"
        assert search.recipient == "me@example.com"
        assert search.gender == "Female"
        assert search.max_age_months == 18
        assert search.max_age_exclusive is True
        assert search.max_size == "medium"
        assert search.active_only is True

    def test_second_search_age_any_disables_the_ceiling(self):
        second = load_searches(
            {"EMAIL": "me@example.com", "SECOND_EMAIL": "p@example.com",
             "SECOND_MAX_AGE_MONTHS": "any"}
        )[1]
        assert second.max_age_months is None
        assert "months" not in second.criteria_label()

    def test_second_search_age_default_kept_when_unset(self):
        second = load_searches(
            {"EMAIL": "me@example.com", "SECOND_EMAIL": "p@example.com"}
        )[1]
        assert second.max_age_months == 12

    def test_max_age_override(self):
        search = load_searches({"EMAIL": "me@example.com", "MAX_AGE_MONTHS": "6"})[0]
        assert search.max_age_months == 6
        assert search.max_age_exclusive is True

    def test_gender_override(self):
        main = load_searches({"EMAIL": "me@example.com"})[0]
        assert main.gender == "Female"
        any_gender = load_searches({"EMAIL": "me@example.com", "GENDER": "any"})[0]
        assert any_gender.gender is None
        male = load_searches({"EMAIL": "me@example.com", "GENDER": "Male"})[0]
        assert male.gender == "Male"

    def test_second_search_from_env(self):
        searches = load_searches(
            {
                "EMAIL": "me@example.com",
                "MAX_DISTANCE_MILES": "150",
                "SECOND_EMAIL": "paul@example.com",
                "SECOND_ORIGIN": "BB11 4RL, UK",
                "SECOND_MAX_DRIVE_MINUTES": "120",
                "SECOND_BREED": "labrador, retriever",
                "SECOND_MAX_AGE_MONTHS": "12",
                "SECOND_GENDER": "any",
            }
        )
        assert [s.name for s in searches] == ["main", "second"]
        second = searches[1]
        assert second.recipient == "paul@example.com"
        assert second.gender is None
        assert second.breed_keywords == ("labrador", "retriever")
        assert second.max_drive_minutes == 120
        assert second.max_age_months == 12
        assert second.cache_dir == "second"
        assert second.distance_file == "distances-second.json"
        assert second.duration_file == "durations-second.json"
        assert second.active_only is False

    def test_second_search_requires_email(self):
        searches = load_searches({"EMAIL": "me@example.com", "SECOND_BREED": "lab"})
        assert len(searches) == 1

    def test_third_search_clones_primary_and_doubles_distance(self):
        searches = load_searches(
            {
                "EMAIL": "me@example.com",
                "MAX_DISTANCE_MILES": "150",
                "THIRD_EMAIL": "me@example.com",
                "THIRD_BREED": "lurcher, whippet, collie",
            }
        )
        assert [s.name for s in searches] == ["main", "third"]
        main, third = searches
        assert third.recipient == "me@example.com"
        assert third.gender == main.gender == "Female"
        assert third.max_age_months == main.max_age_months == 18
        assert third.max_age_exclusive is True
        assert third.max_size == main.max_size == "medium"
        assert third.origin == main.origin
        assert third.max_distance_miles == 300.0
        assert third.breed_keywords == ("lurcher", "whippet", "collie")
        assert third.cache_dir == "third"
        assert third.active_only is False
        assert third.distance_file == "distances.json"
        assert third.max_drive_minutes is None

    def test_third_search_overrides(self):
        third = load_searches(
            {
                "EMAIL": "me@example.com",
                "THIRD_EMAIL": "other@example.com",
                "THIRD_GENDER": "any",
                "THIRD_MAX_AGE_MONTHS": "any",
                "THIRD_MAX_SIZE": "any",
                "THIRD_MAX_DISTANCE_MILES": "250",
            }
        )[1]
        assert third.recipient == "other@example.com"
        assert third.gender is None
        assert third.max_age_months is None
        assert third.max_size is None
        assert third.max_distance_miles == 250.0

    def test_third_search_blank_gender_clones_primary(self):
        third = load_searches(
            {"EMAIL": "me@example.com", "THIRD_EMAIL": "me@example.com",
             "THIRD_GENDER": ""}
        )[1]
        assert third.gender == "Female"

    def test_third_search_origin_override_gets_own_distance_cache(self):
        third = load_searches(
            {"EMAIL": "me@example.com", "THIRD_EMAIL": "me@example.com",
             "THIRD_ORIGIN": "M1 1AE, UK"}
        )[1]
        assert third.origin == "M1 1AE, UK"
        assert third.distance_file == "distances-third.json"

    def test_third_search_requires_email(self):
        searches = load_searches(
            {"EMAIL": "me@example.com", "THIRD_BREED": "lurcher"}
        )
        assert [s.name for s in searches] == ["main"]

    def test_missing_max_distance_means_no_distance_filter(self):
        search = load_searches({"EMAIL": "me@example.com"})[0]
        assert search.max_distance_miles is None

    def test_max_size_override_and_any(self):
        small = load_searches({"EMAIL": "me@example.com", "MAX_SIZE": "small"})[0]
        assert small.max_size == "small"
        any_size = load_searches({"EMAIL": "me@example.com", "MAX_SIZE": "any"})[0]
        assert any_size.max_size is None
        junk = load_searches({"EMAIL": "me@example.com", "MAX_SIZE": "nonsense"})[0]
        assert junk.max_size == "medium"

    def test_invalid_max_distance_falls_back_to_default(self):
        search = load_searches(
            {"EMAIL": "me@example.com", "MAX_DISTANCE_MILES": "nonsense"}
        )[0]
        assert search.max_distance_miles == 120.0


class TestSelect:
    def test_filters_gender(self):
        search = Search(name="main", recipient="a@b", gender="Female")
        dogs = [_dog(), _dog(name="Rex", gender="Male")]
        result, parts = search.select(dogs)
        assert [d.name for d in result] == ["Bella"]
        assert parts == ["—1 gender"]

    def test_any_gender_keeps_males(self):
        search = Search(name="second", recipient="a@b")
        dogs = [_dog(gender="Male"), _dog(gender="Female")]
        result, _ = search.select(dogs)
        assert len(result) == 2

    def test_filters_age(self):
        search = Search(name="main", recipient="a@b", max_age_months=12)
        dogs = [_dog(age="6 Months"), _dog(name="Old", age="2 Years")]
        result, parts = search.select(dogs)
        assert [d.name for d in result] == ["Bella"]
        assert parts == ["—1 age"]

    def test_exclusive_age_ceiling_drops_exactly_12_months(self):
        search = Search(
            name="main", recipient="a@b", max_age_months=12, max_age_exclusive=True
        )
        dogs = [
            _dog(name="Eleven", age="11 Months"),
            _dog(name="Twelve", age="1 Year Old"),
        ]
        result, parts = search.select(dogs)
        assert [d.name for d in result] == ["Eleven"]
        assert parts == ["—1 age"]

    def test_min_age(self):
        search = Search(
            name="second", recipient="a@b", min_age_months=3, max_age_months=6
        )
        dogs = [
            _dog(age="2 Months"),
            _dog(name="Six", age="6 Months"),
            _dog(name="Eight", age="8 Months"),
        ]
        result, _ = search.select(dogs)
        assert [d.name for d in result] == ["Six"]

    def test_five_year_ceiling_includes_four_and_excludes_six(self):
        search = Search(name="second", recipient="a@b", max_age_months=60)
        dogs = [
            _dog(name="Four", age="4 years"),
            _dog(name="Five", age="5 years"),
            _dog(name="Six", age="6 years"),
        ]
        result, _ = search.select(dogs)
        assert [d.name for d in result] == ["Four", "Five"]

    def test_exclusive_18_month_ceiling(self):
        search = Search(
            name="main", recipient="a@b", max_age_months=18, max_age_exclusive=True
        )
        dogs = [
            _dog(name="Five", age="5 Months"),
            _dog(name="Seventeen", age="17 Months"),
            _dog(name="Eighteen", age="18 Months"),
            _dog(name="Adult", age="2 Years"),
        ]
        result, parts = search.select(dogs)
        assert [d.name for d in result] == ["Five", "Seventeen"]
        assert parts == ["—2 age"]

    def test_paired_gender_matches_either_side(self):
        search = Search(name="main", recipient="a@b", gender="Female")
        dogs = [_dog(name="Pair", gender="Male & Female")]
        result, _ = search.select(dogs)
        assert [d.name for d in result] == ["Pair"]

    def test_unparseable_age_is_kept(self):
        search = Search(name="main", recipient="a@b", max_age_months=12)
        result, _ = search.select([_dog(age="unknown")])
        assert len(result) == 1

    def test_filters_breed_keywords_case_insensitive(self):
        search = Search(
            name="second", recipient="a@b", breed_keywords=("labrador",)
        )
        dogs = [
            _dog(breed="Labrador Retriever"),
            _dog(name="Cross", breed="Labrador Cross"),
            _dog(name="Spaniel", breed="Cocker Spaniel"),
            _dog(name="Blank", breed=""),
        ]
        result, parts = search.select(dogs)
        assert [d.name for d in result] == ["Bella", "Cross"]
        assert parts == ["—2 breed"]

    def test_max_size_medium_drops_large_and_giant(self):
        search = Search(name="main", recipient="a@b", max_size="medium")
        dogs = [
            _dog(name="Tiny", breed="Chihuahua"),
            _dog(name="Staffie", breed="Staffordshire Bull Terrier"),
            _dog(name="Lab", breed="Labrador Retriever"),
            _dog(name="Mastiff", breed="Mastiff Cross"),
        ]
        result, parts = search.select(dogs)
        assert [d.name for d in result] == ["Tiny", "Staffie"]
        assert parts == ["—2 size"]

    def test_size_unknown_breeds_are_kept(self):
        search = Search(name="main", recipient="a@b", max_size="medium")
        dogs = [_dog(name="Mix", breed="Mixed Breed"), _dog(name="Blank", breed="")]
        result, parts = search.select(dogs)
        assert len(result) == 2
        assert parts == []

    def test_small_ceiling_drops_medium(self):
        search = Search(name="main", recipient="a@b", max_size="small")
        dogs = [_dog(name="Pug", breed="Pug"), _dog(name="Beagle", breed="Beagle")]
        result, _ = search.select(dogs)
        assert [d.name for d in result] == ["Pug"]

    def test_breed_keywords_match_crosses(self):
        search = Search(
            name="third",
            recipient="a@b",
            breed_keywords=("lurcher", "whippet", "collie"),
            max_size="medium",
        )
        dogs = [
            _dog(name="L", breed="Lurcher Cross"),
            _dog(name="W", breed="Whippet x Terrier"),
            _dog(name="C", breed="Collie Crossbreed"),
            _dog(name="B", breed="Border Collie"),
            _dog(name="Lab", breed="Labrador"),
        ]
        result, parts = search.select(dogs)
        assert [d.name for d in result] == ["L", "W", "C", "B"]
        assert parts == ["—1 breed"]

    def test_no_size_ceiling_keeps_everything(self):
        search = Search(name="second", recipient="a@b")
        result, _ = search.select([_dog(breed="Mastiff")])
        assert len(result) == 1


class TestPresentation:
    def test_label_for_second_search(self):
        search = Search(
            name="second",
            recipient="a@b",
            origin_label="BB11 4RL",
            max_drive_minutes=120,
            max_age_months=12,
            breed_keywords=("labrador",),
        )
        assert search.criteria_label() == (
            "Labrador · any gender · under 1 year · within 2h of BB11 4RL"
        )

    def test_label_for_main_search(self):
        search = Search(
            name="main",
            recipient="a@b",
            gender="Female",
            max_age_months=18,
            max_age_exclusive=True,
            max_size="medium",
            max_distance_miles=150,
        )
        assert search.criteria_label() == (
            "Female · under 18 months · medium or smaller · within 150 mi of Worcester"
        )

    def test_cache_path_uses_profile_dir(self):
        search = Search(name="second", recipient="a@b", cache_dir="second")
        path = search.cache_path("/tmp/data", "dogs.txt")
        assert path == Path("/tmp/data/second/dogs.txt")

    def test_cache_path_primary_is_flat(self):
        search = Search(name="main", recipient="a@b")
        assert search.cache_path("/tmp/data", "dogs.txt") == Path(
            "/tmp/data/dogs.txt"
        )


class TestCacheHelpers:
    def test_round_trip(self, tmp_path: Path):
        path = tmp_path / "nested" / "dogs.txt"
        dogs = [_dog(), _dog(name="Rex", url="https://example.org/rex")]
        save_cached_dogs(path, dogs)
        assert load_cached_urls(path) == {
            "https://example.org/bella",
            "https://example.org/rex",
        }

    def test_missing_file_is_empty(self, tmp_path: Path):
        assert load_cached_urls(tmp_path / "nope.txt") == set()


class TestFilterByDrive:
    @staticmethod
    def _lookup(miles=None, minutes=None) -> DistanceLookup:
        lookup = DistanceLookup.__new__(DistanceLookup)
        lookup._cache = miles or {}
        lookup._duration_cache = minutes or {}
        lookup._api_key = ""
        lookup._data_dir = None
        lookup._duration_path = None
        return lookup

    def test_excludes_beyond_drive_time(self):
        lookup = self._lookup(minutes={"Near": 60.0, "Far": 180.0})
        dogs = [_dog(location="Near"), _dog(name="Far", location="Far")]
        result = filter_dogs_by_drive(dogs, lookup, max_drive_minutes=120)
        assert [d.name for d in result] == ["Bella"]

    def test_includes_unknown_drive_time(self):
        lookup = self._lookup(minutes={})
        result = filter_dogs_by_drive([_dog()], lookup, max_drive_minutes=120)
        assert len(result) == 1

    def test_both_limits_must_pass(self):
        lookup = self._lookup(
            miles={"Near": 50.0}, minutes={"Near": 180.0}
        )
        result = filter_dogs_by_drive(
            [_dog(location="Near")],
            lookup,
            max_distance_miles=100,
            max_drive_minutes=120,
        )
        assert result == []

    def test_near_dog_passes_both(self):
        lookup = self._lookup(miles={"Near": 50.0}, minutes={"Near": 90.0})
        result = filter_dogs_by_drive(
            [_dog(location="Near")],
            lookup,
            max_distance_miles=100,
            max_drive_minutes=120,
        )
        assert len(result) == 1
