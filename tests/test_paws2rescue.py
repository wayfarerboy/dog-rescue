"""Tests for the Paws2Rescue checker (static Astro site)."""

from sites.paws2rescue import Paws2RescueChecker


def checker(tmp_path):
    return Paws2RescueChecker(str(tmp_path))


LISTING = """
<ul class="grid c3 dogs" data-dogs>
  <li class="tile" data-sex="Good Boy" data-size="Medium"
      data-location="Romania">
    <div class="pic tall"><img src="/media/lib/barky.webp" alt=""></div>
    <div class="body">
      <h2><a href="/dog/barky/">Barky</a></h2>
      <ul class="chips"><li>Good Boy</li><li>Medium</li><li>Romania</li></ul>
    </div>
  </li>
  <li class="tile" data-sex="Good Girl" data-size="Small"
      data-location="England">
    <div class="pic tall"><img src="/media/lib/eva.webp" alt=""></div>
    <div class="body">
      <h2><a href="/dog/eva/">Eva    Reserved</a></h2>
      <ul class="chips"><li>Good Girl</li><li>Small</li><li>England</li></ul>
    </div>
  </li>
  <li class="tile" data-sex="Good Girl" data-size="Small"
      data-location="Romania">
    <div class="body">
      <h2><a href="/dog/olive/">Olive Available Soon</a></h2>
    </div>
  </li>
</ul>
"""

DETAIL = """
<main>
  <p><strong>Name:</strong> Barky</p>
  <p><strong>Gender:</strong> Male</p>
  <p><strong>Age: approx.</strong> 2 Years old</p>
  <p><strong>DOB approx.</strong> 10/2024</p>
</main>
"""


class TestParse:
    def test_empty_listing(self, tmp_path):
        assert checker(tmp_path).parse("<ul data-dogs></ul>") == []

    def test_parses_card(self, tmp_path):
        dogs = checker(tmp_path).parse(LISTING)
        assert len(dogs) == 1  # reserved Eva is dropped
        dog = dogs[0]
        assert dog.name == "Barky"
        assert dog.gender == "Male"
        assert dog.location == "Romania"
        assert dog.breed == ""
        assert dog.age == ""
        assert dog.status == "Available"
        assert dog.url == "https://paws2rescue.com/dog/barky/"
        assert dog.photo_url == "/media/lib/barky.webp"

    def test_reserved_dog_skipped(self, tmp_path):
        names = [d.name for d in checker(tmp_path).parse(LISTING)]
        assert "Eva    Reserved" not in names

    def test_available_soon_dog_skipped(self, tmp_path):
        names = [d.name for d in checker(tmp_path).parse(LISTING)]
        assert "Olive Available Soon" not in names

    def test_senior_label_becomes_age(self, tmp_path):
        html = (
            '<ul data-dogs><li class="tile" data-sex="Good Girl">'
            '<h2><a href="/dog/matilda/">Matilda (Senior)</a></h2></li></ul>'
        )
        dogs = checker(tmp_path).parse(html)
        assert dogs[0].age == "Senior"

    def test_missing_link_skipped(self, tmp_path):
        html = '<ul data-dogs><li class="tile"><h2>No link</h2></li></ul>'
        assert checker(tmp_path).parse(html) == []

    def test_gender_normalisation(self, tmp_path):
        assert Paws2RescueChecker._normalize_gender("Good Girl") == "Female"
        assert Paws2RescueChecker._normalize_gender("Good Boy") == "Male"
        assert Paws2RescueChecker._normalize_gender("") == ""


class TestDetail:
    def test_parse_detail_age(self, tmp_path):
        age, breed, _ = checker(tmp_path)._parse_detail(DETAIL)
        assert age == "2 Years"
        assert breed == ""

    def test_parse_detail_breed(self, tmp_path):
        html = "<p><strong>Breed:</strong> Labrador Cross</p>"
        _, breed, _ = checker(tmp_path)._parse_detail(html)
        assert breed == "Labrador Cross"

    def test_parse_detail_half_year_age(self, tmp_path):
        html = "<p><strong>Age: approx.</strong> 1\u00bd Years old</p>"
        age, _, _ = checker(tmp_path)._parse_detail(html)
        assert age == "1\u00bd Years"

    def test_parse_detail_missing_age(self, tmp_path):
        html = "<p><strong>Name:</strong> Elsie</p>"
        age, breed, _ = checker(tmp_path)._parse_detail(html)
        assert age == ""
        assert breed == ""

    def test_parse_detail_fields_in_one_paragraph(self, tmp_path):
        # Live profiles pack every field into one <p>; the age must not be
        # lost just because the paragraph does not start with "Age:".
        html = (
            "<p>Name: Elsie Gender: Female Age: approx. 3 Years old "
            "DOB approx. 2023 Estimated size: Small to Medium</p>"
        )
        age, _, _ = checker(tmp_path)._parse_detail(html)
        assert age == "3 Years"

    def test_parse_detail_age_from_prose(self, tmp_path):
        html = (
            "<p>Bertie (F) is a gorgeous, large size cross. "
            "She is 6-7 years old, and around 30kg.</p>"
        )
        age, _, _ = checker(tmp_path)._parse_detail(html)
        assert age == "6-7 Years"

    def test_parse_detail_age_from_prose_prefers_structured_field(self, tmp_path):
        html = (
            "<p>Name: Dottie Age: approx. 8 Years old</p><p>Dottie is a gentle 8-year-old girl.</p>"
        )
        age, _, _ = checker(tmp_path)._parse_detail(html)
        assert age == "8 Years"

    def test_parse_detail_og_image(self, tmp_path):
        html = '<meta property="og:image" content="https://x/dog.jpg">'
        *_, photo = checker(tmp_path)._parse_detail(html)
        assert photo == "https://x/dog.jpg"

    def test_extract_from_profile(self, tmp_path):
        fields = checker(tmp_path).extract_from_profile(DETAIL)
        assert fields["age"] == "2 Years"
        assert "breed" not in fields


class TestGetAll:
    def test_enriches_from_detail_pages(self, tmp_path, monkeypatch):
        c = checker(tmp_path)
        monkeypatch.setattr(c, "fetch", lambda: LISTING)
        monkeypatch.setattr(c, "_fetch_detail", lambda url: DETAIL)
        dogs = c.get_all()
        assert len(dogs) == 1
        assert dogs[0].age == "2 Years"

    def test_detail_failure_keeps_listing_data(self, tmp_path, monkeypatch):
        c = checker(tmp_path)
        monkeypatch.setattr(c, "fetch", lambda: LISTING)

        def boom(url):
            raise RuntimeError("nope")

        monkeypatch.setattr(c, "_fetch_detail", boom)
        dogs = c.get_all()
        assert len(dogs) == 1
        assert dogs[0].name == "Barky"
        assert dogs[0].age == ""

    def test_bypasses_distance_filter(self, tmp_path):
        assert checker(tmp_path).bypass_distance_filter is True
