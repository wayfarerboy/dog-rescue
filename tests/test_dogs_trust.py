from datetime import date

from sites.dogs_trust import DogsTrustChecker


class TestComputeAge:
    def test_under_one_year(self):
        today = date.today()
        dob = date(today.year, today.month - 5, 1).isoformat()
        assert DogsTrustChecker._compute_age(dob) == "5 Months"

    def test_exactly_one_year(self):
        today = date.today()
        dob = date(today.year - 1, today.month, today.day).isoformat()
        assert DogsTrustChecker._compute_age(dob) == "1 Year Old"

    def test_over_one_year(self):
        today = date.today()
        dob = date(today.year - 2, today.month, today.day).isoformat()
        assert DogsTrustChecker._compute_age(dob) == "2 Years Old"

    def test_empty_string(self):
        assert DogsTrustChecker._compute_age("") == ""

    def test_invalid_date(self):
        assert DogsTrustChecker._compute_age("not-a-date") == "not-a-date"

    def test_zero_months(self):
        today = date.today()
        dob = today.isoformat()
        assert DogsTrustChecker._compute_age(dob) == "0 Months"


class TestParse:
    def test_parse_empty_json(self, tmp_path):
        c = DogsTrustChecker(str(tmp_path))
        assert c.parse("[]") == []

    def test_parse_invalid_json(self, tmp_path):
        c = DogsTrustChecker(str(tmp_path))
        assert c.parse("not json") == []

    def test_parse_single_dog(self, tmp_path):
        c = DogsTrustChecker(str(tmp_path))
        raw = (
            '[{"name":"Bella","dob":"2023-06-15","gender":"F",'
            '"breed":"Labrador","frontEndBreedName":"Labrador Retriever",'
            '"centreName":"Cardiff","status":"Available","url":"/dogs/bella"}]'
        )
        dogs = c.parse(raw)
        assert len(dogs) == 1
        d = dogs[0]
        assert d.name == "Bella"
        assert d.gender == "Female"
        assert d.breed == "Labrador Retriever"
        assert d.location == "Cardiff"
        assert d.status == "Available"
        assert d.url == "https://www.dogstrust.org.uk/dogs/bella"

    def test_parse_falls_back_to_breed_field(self, tmp_path):
        c = DogsTrustChecker(str(tmp_path))
        raw = (
            '[{"name":"Rex","dob":"2023-01-01","gender":"M",'
            '"breed":"Mixed","centreName":"London","status":"For Foster",'
            '"url":"/dogs/rex"}]'
        )
        dogs = c.parse(raw)
        assert dogs[0].breed == "Mixed"
        assert dogs[0].gender == "M"  # not "Female" since gender != "F"

    def test_parse_missing_fields(self, tmp_path):
        c = DogsTrustChecker(str(tmp_path))
        dogs = c.parse('[{}]')
        assert len(dogs) == 1
        d = dogs[0]
        assert d.name == ""
        assert d.age == ""
        assert d.breed == ""

    def test_parse_multiple_dogs(self, tmp_path):
        c = DogsTrustChecker(str(tmp_path))
        raw = (
            '[{"name":"A","url":"/a"},{"name":"B","url":"/b"},'
            '{"name":"C","url":"/c"}]'
        )
        assert len(c.parse(raw)) == 3

    def test_parse_breed_falls_back_to_url_slug(self, tmp_path):
        """Many dogs have null breeds; the URL slug still identifies them."""
        c = DogsTrustChecker(str(tmp_path))
        raw = (
            '[{"name":"Bailey","url":"/rehoming/dogs/retriever-labrador/3668773",'
            '"breed":null,"frontEndBreedName":null,"gender":"M"}]'
        )
        dogs = c.parse(raw)
        assert dogs[0].breed == "Retriever Labrador"


class TestFeedScope:
    def test_query_covers_ages_up_to_five_years(self):
        """Profiles may allow up to 5 years, so the feed must supply them."""
        query = DogsTrustChecker.QUERY
        for band in (
            "Under 6 months",
            "6 - 12 months",
            "1 - 2 years",
            "2 - 5 years",
        ):
            assert band in query


class TestFetchPagination:
    def test_fetches_every_page_even_when_page_size_differs(self, monkeypatch, tmp_path):
        """The API returns 15 per page, not PAGE_SIZE; total must drive the loop."""
        pages = {0: [f"/dogs/{i}" for i in range(15)],
                 1: [f"/dogs/{i}" for i in range(15, 30)],
                 2: [f"/dogs/{i}" for i in range(30, 33)]}
        calls = []

        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload

            def raise_for_status(self):
                pass

            def json(self):
                return self._payload

        def fake_post(url, json=None, headers=None, timeout=None):
            page = json["variables"]["page"]
            calls.append(page)
            results = [
                {"name": f"Dog {url}", "url": url} for url in pages.get(page, [])
            ]
            return FakeResponse({
                "data": {
                    "searchFilterDogs": {
                        "totalResults": 33,
                        "results": results,
                    }
                }
            })

        monkeypatch.setattr("sites.dogs_trust.requests.post", fake_post)
        c = DogsTrustChecker(str(tmp_path))
        dogs = c.parse(c.fetch())

        assert len(dogs) == 33
        assert calls == [0, 1, 2]
