"""Tests for the Wild Acre checker (2025 site rebuild)."""

from sites.wild_acre import LOCATION, WildAcreChecker


def checker(tmp_path):
    return WildAcreChecker(str(tmp_path))


LISTING = """
<section class="animal__area-three">
  <div class="row">
    <div class="col-xl-4 col-md-6">
      <div class="animal__item">
        <div class="animal__thumb">
          <a href="https://wildacrerescue.co.uk/pets/bella">
            <img src="https://wildacrerescue.co.uk/uploads/bella.webp" alt="Bella">
          </a>
        </div>
        <div class="animal__content">
          <h4 class="title">
            <a href="https://wildacrerescue.co.uk/pets/bella">Bella</a>
          </h4>
          <div class="pet-info">
            <ul class="list-wrap">
              <li>Gender: <span>Female</span></li>
              <li>Breed: <span>Labrador Cross</span></li>
            </ul>
          </div>
          <div class="location"><span>Foster </span></div>
        </div>
      </div>
    </div>
    <div class="col-xl-4 col-md-6">
      <div class="animal__item">
        <div class="animal__content">
          <h4 class="title">
            <a href="https://wildacrerescue.co.uk/pets/rex">Rex</a>
          </h4>
          <div class="pet-info">
            <ul class="list-wrap">
              <li>Gender: <span>Male</span></li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  </div>
</section>
"""

DETAIL = """
<ul class="facts">
  <li><span>Status:</span>Available</li>
  <li><span>Breed:</span>Labrador Cross</li>
  <li><span>Gender:</span>Female</li>
  <li>
    <span>Estimated Age:</span>
    Approx. 4 months old
  </li>
</ul>
"""


class TestParse:
    def test_empty_listing(self, tmp_path):
        assert checker(tmp_path).parse("<section></section>") == []

    def test_parses_card(self, tmp_path):
        dogs = checker(tmp_path).parse(LISTING)
        assert len(dogs) == 2
        dog = dogs[0]
        assert dog.name == "Bella"
        assert dog.gender == "Female"
        assert dog.breed == "Labrador Cross"
        assert dog.location == "Foster"
        assert dog.url == "https://wildacrerescue.co.uk/pets/bella"
        assert dog.photo_url.endswith("bella.webp")
        assert dog.status == "Available"
        assert dog.age == ""

    def test_missing_location_falls_back(self, tmp_path):
        dogs = checker(tmp_path).parse(LISTING)
        assert dogs[1].location == LOCATION

    def test_reserved_card_marked(self, tmp_path):
        html = LISTING.replace(">Bella<", ">Bella Reserved<")
        dogs = checker(tmp_path).parse(html)
        assert dogs[0].status == "Reserved"

    def test_missing_title_skipped(self, tmp_path):
        html = '<div class="animal__item"><div class="animal__content"></div></div>'
        assert checker(tmp_path).parse(html) == []


class TestProfile:
    def test_extract_from_profile(self, tmp_path):
        fields = checker(tmp_path).extract_from_profile(DETAIL)
        assert fields == {
            "status": "Available",
            "breed": "Labrador Cross",
            "gender": "Female",
            "age": "4 months",
        }

    def test_get_all_enriches_from_detail(self, tmp_path, monkeypatch):
        c = checker(tmp_path)
        monkeypatch.setattr(c, "fetch", lambda: LISTING)
        monkeypatch.setattr(c, "_fetch_detail", lambda url: DETAIL)
        dogs = c.get_all()
        assert dogs[0].age == "4 months"
        assert dogs[0].status == "Available"
        assert dogs[0].breed == "Labrador Cross"

    def test_detail_failure_keeps_listing_data(self, tmp_path, monkeypatch):
        c = checker(tmp_path)
        monkeypatch.setattr(c, "fetch", lambda: LISTING)

        def boom(url):
            raise RuntimeError("nope")

        monkeypatch.setattr(c, "_fetch_detail", boom)
        dogs = c.get_all()
        assert len(dogs) == 2
        assert dogs[0].name == "Bella"
        assert dogs[0].age == ""
