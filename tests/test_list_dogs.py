"""Tests for list_dogs.py — terminal listing of available dogs."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import list_dogs
from ignore import IgnoredList
from sites.base import Dog


def make_dog(
    name: str = "Bella",
    age: str = "6 Months",
    gender: str = "Female",
    breed: str = "Spaniel",
    url: str = "https://example.org/bella",
    status: str = "Available",
    location: str = "Cardiff",
    photo_url: str = "",
) -> Dog:
    return Dog(
        name=name,
        age=age,
        gender=gender,
        breed=breed,
        url=url,
        status=status,
        location=location,
        photo_url=photo_url,
    )


class TestDogFromLine:
    def test_parses_full_line(self):
        line = "Available | Bella | 6 Months | Female | Spaniel | Cardiff | https://img | https://ex.org/b"
        dog = list_dogs.dog_from_line(line)
        assert dog.status == "Available"
        assert dog.name == "Bella"
        assert dog.age == "6 Months"
        assert dog.gender == "Female"
        assert dog.breed == "Spaniel"
        assert dog.location == "Cardiff"
        assert dog.photo_url == "https://img"
        assert dog.url == "https://ex.org/b"

    def test_parses_minimal_line(self):
        line = " |  |  |  |  |  |  | https://ex.org/b"
        dog = list_dogs.dog_from_line(line)
        assert dog.url == "https://ex.org/b"
        assert dog.name == ""

    def test_handles_pipes_in_fields(self):
        line = "Available | Fido | 2 Years | Male | Lab | London |  | https://ex.org/fido"
        dog = list_dogs.dog_from_line(line)
        assert dog.breed == "Lab"
        assert dog.url == "https://ex.org/fido"


class TestFormatTable:
    def test_single_dog(self):
        dogs = [make_dog()]
        table = list_dogs.format_table([("Test Site", dogs)])
        lines = table.strip().splitlines()
        assert len(lines) >= 2  # header + at least 1 data row
        assert "status" in lines[0].lower()
        assert "Bella" in table
        assert "https://example.org/bella" in table

    def test_multiple_dogs_and_sites(self):
        dogs1 = [make_dog(name="Bella"), make_dog(name="Luna", url="https://ex.org/luna")]
        dogs2 = [make_dog(name="Max", gender="Male", url="https://ex.org/max")]
        table = list_dogs.format_table([("Site A", dogs1), ("Site B", dogs2)])
        assert "Bella" in table
        assert "Luna" in table
        assert "Max" in table

    def test_empty_list(self):
        table = list_dogs.format_table([])
        assert table == "No dogs found."

    def test_pipe_delimited(self):
        dogs = [make_dog()]
        table = list_dogs.format_table([("Test", dogs)])
        data_lines = [
            line
            for line in table.strip().splitlines()
            if line.startswith("Available")
        ]
        assert len(data_lines) == 1
        assert " | " in data_lines[0]


class TestIgnoredMarker:
    def test_table_marks_ignored_dog(self, tmp_path: Path):
        ignored = IgnoredList(str(tmp_path))
        ignored.add("https://example.org/bella")
        dogs = [make_dog(), make_dog(name="Luna", url="https://example.org/luna")]
        table = list_dogs.format_table([("Test", dogs)], ignored=ignored)
        assert "https://example.org/bella  [I]" in table
        assert "https://example.org/luna" in table
        assert "https://example.org/luna  [I]" not in table

    def test_table_marks_nothing_when_no_ignored(self, tmp_path: Path):
        ignored = IgnoredList(str(tmp_path))
        dogs = [make_dog()]
        table = list_dogs.format_table([("Test", dogs)], ignored=ignored)
        assert "[I]" not in table

    def test_html_dims_and_badges_ignored(self, tmp_path: Path):
        ignored = IgnoredList(str(tmp_path))
        ignored.add("https://example.org/bella")
        dogs = [make_dog(), make_dog(name="Luna", url="https://example.org/luna")]
        html = list_dogs.format_html([("Test", dogs)], ignored=ignored)
        assert "ignored" in html
        assert "line-through" in html
        assert "opacity:0.45" in html

    def test_html_counts_new_vs_ignored(self, tmp_path: Path):
        ignored = IgnoredList(str(tmp_path))
        ignored.add("https://example.org/bella")
        dogs = [make_dog(), make_dog(name="Luna", url="https://example.org/luna")]
        html = list_dogs.format_html([("Test", dogs)], ignored=ignored)
        assert "1 new / 1 ignored" in html

    def test_html_has_toggle_button_per_card(self, tmp_path: Path):
        ignored = IgnoredList(str(tmp_path))
        ignored.add("https://example.org/bella")
        dogs = [make_dog(), make_dog(name="Luna", url="https://example.org/luna")]
        html = list_dogs.format_html([("Test", dogs)], ignored=ignored)
        assert 'data-dog-url="https://example.org/bella"' in html
        assert 'data-dog-url="https://example.org/luna"' in html
        # two actual buttons (the JS also references the class via querySelector)
        assert html.count('class="disc-btn"') == 2
        # ignored dog's button reads "Un-ignore"
        assert "Un-ignore" in html

    def test_html_embeds_live_script(self, tmp_path: Path):
        dogs = [make_dog()]
        html = list_dogs.format_html([("Test", dogs)], ignored=IgnoredList(str(tmp_path)))
        assert "<script>" in html
        assert "/api/ignored/toggle" in html


class TestListCached:
    def test_reads_cache_files(self, tmp_path: Path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "cotswolds.txt").write_text(
            "Available | Bella | 6 Months | Female | Spaniel | Cardiff |  | https://ex.org/b\n"
        )

        with patch("list_dogs.get_active_checkers") as mock_registry:
            mock_checker = type(
                "Fake", (), {"data_file": "cotswolds.txt", "site_name": "Cotswolds"}
            )()
            mock_registry.return_value = [mock_checker]

            results = list_dogs.list_cached(str(data_dir))
            assert len(results) == 1
            site_name, dogs = results[0]
            assert site_name == "Cotswolds"
            assert len(dogs) == 1
            assert dogs[0].name == "Bella"

    def test_missing_cache_file_is_skipped(self, tmp_path: Path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        with patch("list_dogs.get_active_checkers") as mock_registry:
            mock_checker = type(
                "Fake", (), {"data_file": "nonexistent.txt", "site_name": "Ghost"}
            )()
            mock_registry.return_value = [mock_checker]

            results = list_dogs.list_cached(str(data_dir))
            assert results == []

    def test_does_not_modify_cache(self, tmp_path: Path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        cache_file = data_dir / "test.txt"
        original = "Available | Bella | 6 Months | Female | Spaniel | Cardiff |  | https://ex.org/b\n"
        cache_file.write_text(original)
        mtime_before = cache_file.stat().st_mtime

        with patch("list_dogs.get_active_checkers") as mock_registry:
            mock_checker = type("Fake", (), {"data_file": "test.txt", "site_name": "Test"})()
            mock_registry.return_value = [mock_checker]

            list_dogs.list_cached(str(data_dir))

        assert cache_file.read_text() == original
        assert cache_file.stat().st_mtime == mtime_before

    def test_list_cached_for_search_reads_profile_cache(self, tmp_path: Path):
        from searches import Search

        data_dir = tmp_path / "data"
        third_dir = data_dir / "third"
        third_dir.mkdir(parents=True)
        (third_dir / "test.txt").write_text(
            "Available | Bella | 6 Months | Female | Lurcher | Cardiff |  | https://ex.org/b\n"
        )
        search = Search(name="third", recipient="a@b", cache_dir="third")
        mock_checker = type(
            "Fake", (), {"data_file": "test.txt", "site_name": "Test"}
        )()

        with patch("sites.registry.get_checkers", return_value=[mock_checker]):
            results = list_dogs.list_cached_for_search(str(data_dir), search)

        assert results == [("Test", results[0][1])]
        assert results[0][1][0].name == "Bella"


class TestMainSearchFlag:
    def _run_main(self, tmp_path: Path, monkeypatch, argv, search):
        from searches import Search

        monkeypatch.setattr(list_dogs, "DATA_DIR", tmp_path)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr("sys.argv", ["list_dogs.py", *argv])
        monkeypatch.setattr("dog_rescue.load_env", lambda: {})
        monkeypatch.setattr("searches.load_searches", lambda env: [search])
        return Search

    def test_search_third_writes_profile_html(self, tmp_path: Path, monkeypatch):
        from searches import Search

        search = Search(
            name="third", recipient="a@b", cache_dir="third",
            breed_keywords=("lurcher",),
        )
        self._run_main(tmp_path, monkeypatch, ["--html", "--cached", "--search", "third"], search)
        third_dogs = [make_dog(name="Lassie", breed="Lurcher", url="https://ex.org/l")]
        with patch("list_dogs.list_cached_for_search", return_value=[("Test", third_dogs)]):
            list_dogs.main()

        html = (tmp_path / "dogs-third.html").read_text()
        assert "Lassie" in html
        assert "Lurcher" in html

    def test_search_main_uses_main_cache_and_dogs_html(self, tmp_path: Path, monkeypatch):
        from searches import Search

        search = Search(name="main", recipient="a@b")
        self._run_main(tmp_path, monkeypatch, ["--html", "--cached", "--search", "main"], search)
        main_dogs = [make_dog(name="Bella")]
        with patch("list_dogs.list_cached", return_value=[("Test", main_dogs)]) as cached:
            list_dogs.main()

        cached.assert_called_once()
        assert (tmp_path / "dogs.html").exists()
        assert not (tmp_path / "dogs-main.html").exists()

    def test_search_missing_value_exits(self, tmp_path: Path, monkeypatch):
        monkeypatch.setattr("sys.argv", ["list_dogs.py", "--cached", "--search"])
        with patch("builtins.print") as mock_print:
            try:
                list_dogs.main()
            except SystemExit as exc:
                assert exc.code == 1
            else:
                raise AssertionError("expected SystemExit")
        assert any(
            "--search requires" in str(call.args[0])
            for call in mock_print.call_args_list
        )


class TestFormatHtml:
    def test_writes_self_contained_html_document(self):
        dogs = [make_dog()]
        html = list_dogs.format_html([("Test Rescue", dogs)])
        assert "<!DOCTYPE html>" in html
        assert "<html" in html
        assert "</html>" in html
        assert "<head>" in html
        assert "<body" in html

    def test_includes_dog_name_and_details(self):
        dogs = [make_dog(name="Bella", breed="Spaniel", age="6 Months",
                         gender="Female", location="Cardiff")]
        html = list_dogs.format_html([("Test Rescue", dogs)])
        assert "Bella" in html
        assert "Spaniel" in html
        assert "6 Months" in html
        assert "Female" in html
        assert "Cardiff" in html

    def test_includes_profile_link(self):
        dogs = [make_dog(url="https://example.org/bella")]
        html = list_dogs.format_html([("Test Rescue", dogs)])
        assert 'href="https://example.org/bella"' in html

    def test_shows_paw_placeholder_when_no_photo(self):
        dogs = [make_dog(photo_url="")]
        html = list_dogs.format_html([("Test Rescue", dogs)])
        assert "🐾" in html

    def test_shows_img_when_photo_url_present(self):
        dogs = [make_dog(photo_url="https://example.org/photo.jpg")]
        html = list_dogs.format_html([("Test Rescue", dogs)])
        assert '<img src="https://example.org/photo.jpg"' in html

    def test_groups_by_site_with_heading_per_rescue(self):
        dogs_a = [make_dog(name="Bella")]
        dogs_b = [make_dog(name="Max", gender="Male", url="https://ex.org/max")]
        html = list_dogs.format_html([
            ("Cotswolds Dogs", dogs_a),
            ("Jerry Green", dogs_b),
        ])
        assert "Cotswolds Dogs" in html
        assert "Jerry Green" in html
        # Site name should appear in a heading
        assert "<h2" in html

    def test_escapes_html_in_dog_data(self):
        dogs = [make_dog(name="<script>alert(1)</script>")]
        html = list_dogs.format_html([("Test", dogs)])
        # The injected payload must be escaped, never emitted raw.
        assert "<script>alert(1)</script>" not in html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html

    def test_empty_results_returns_empty_page(self):
        html = list_dogs.format_html([])
        assert "No dogs found" in html

    def test_no_external_resources(self):
        dogs = [make_dog()]
        html = list_dogs.format_html([("Test", dogs)])
        # Should not load external CSS/JS/font files or CDN hosts.
        # (Styles and the ignore-toggle script are inline; profile links use
        # https which is expected.)
        for external in ["<script src=", "<link ", "@import url(", "googleapis", "cloudflare"]:
            assert external not in html, f"Found external resource: {external}"


class TestListLive:
    def test_fetches_and_parses_all_checkers(self, tmp_path: Path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        fake_dog = make_dog()

        mock_checker = type("Fake", (), {
            "site_name": "Test Site",
            "data_file": "test.txt",
            "fetch": lambda self: "<html></html>",
            "parse": lambda self, raw: [fake_dog],
        })()

        with patch("list_dogs.get_active_checkers", return_value=[mock_checker]):
            results = list_dogs.list_live(str(data_dir))
            assert len(results) == 1
            site_name, dogs = results[0]
            assert site_name == "Test Site"
            assert dogs == [fake_dog]

    def test_checker_error_is_handled(self, tmp_path: Path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        bad_checker = type("Fake", (), {
            "site_name": "Broken",
            "data_file": "broken.txt",
            "fetch": lambda self: (_ for _ in ()).throw(RuntimeError("boom")),
        })()

        with patch("list_dogs.get_active_checkers", return_value=[bad_checker]):
            results = list_dogs.list_live(str(data_dir))
            assert results == []

    def test_does_not_mutate_cache(self, tmp_path: Path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        cache_file = data_dir / "test.txt"
        cache_file.write_text("old data\n")

        fake_dog = make_dog()

        mock_checker = type("Fake", (), {
            "site_name": "Test",
            "data_file": "test.txt",
            "fetch": lambda self: "<html>",
            "parse": lambda self, raw: [fake_dog],
        })()

        with patch("list_dogs.get_active_checkers", return_value=[mock_checker]):
            list_dogs.list_live(str(data_dir))

        # Cache file should not be touched (no _save_current, no overwrite)
        assert cache_file.read_text() == "old data\n"


def test_hide_ignored_restored_before_visibility_on_load() -> None:
    """Persisted 'hide ignored' must be applied before visibility is computed.

    On first load the checkbox is restored from localStorage *after* the page
    computes card visibility. Since applyVisibility() reads the checkbox, a
    late restore means ignored cards stay visible even when the box ends up
    checked. This guards the load-order regression in the embedded JS.
    """
    js = list_dogs._HTML_JS
    # The persisted choice must be restored immediately before the load-time
    # refresh that computes visibility. If they're reordered (or split apart)
    # ignored cards are shown on first load even though 'hide ignored' is set.
    assert "cb.checked = localStorage.getItem(KEY) === '1';\n    refresh(set);" in js, (
        "checkbox state must be restored from localStorage BEFORE "
        "refresh() computes card visibility, else ignored cards are shown "
        "on first load even though 'hide ignored' is set"
    )


class TestOmitEmptyCentres:
    """Rescue centres with no dog 'to show' (all their dogs ignored) are dropped."""

    def _all_ignored(self, tmp_path: Path):
        ignored = IgnoredList(str(tmp_path))
        for url in ("https://ex.org/a", "https://ex.org/b"):
            ignored.add(url)
        dogs = [
            make_dog(name="A", url="https://ex.org/a"),
            make_dog(name="B", url="https://ex.org/b"),
        ]
        return ignored, dogs

    def test_html_drops_all_ignored_centre(self, tmp_path: Path):
        ignored, dogs = self._all_ignored(tmp_path)
        kept = [make_dog(name="C", url="https://ex.org/c")]
        html = list_dogs.format_html(
            [("All Ignored Centre", dogs), ("Kept Centre", kept)], ignored=ignored
        )
        assert "All Ignored Centre" not in html
        assert "Kept Centre" in html

    def test_html_empty_page_when_every_centre_ignored(self, tmp_path: Path):
        ignored, dogs = self._all_ignored(tmp_path)
        html = list_dogs.format_html([("All Ignored Centre", dogs)], ignored=ignored)
        assert "No dogs found" in html
        assert "All Ignored Centre" not in html

    def test_table_drops_all_ignored_centre(self, tmp_path: Path):
        ignored, dogs = self._all_ignored(tmp_path)
        kept = [make_dog(name="C", url="https://ex.org/c")]
        table = list_dogs.format_table(
            [("All Ignored Centre", dogs), ("Kept Centre", kept)], ignored=ignored
        )
        assert "https://ex.org/a" not in table
        assert "https://ex.org/b" not in table
        assert "https://ex.org/c" in table

    def test_mixed_centre_is_kept(self, tmp_path: Path):
        ignored = IgnoredList(str(tmp_path))
        ignored.add("https://ex.org/a")
        dogs = [
            make_dog(name="A", url="https://ex.org/a"),
            make_dog(name="C", url="https://ex.org/c"),
        ]
        html = list_dogs.format_html([("Mixed Centre", dogs)], ignored=ignored)
        assert "Mixed Centre" in html
        assert "https://ex.org/a" in html  # still rendered (dimmed) for the live toggle
        assert "https://ex.org/c" in html
