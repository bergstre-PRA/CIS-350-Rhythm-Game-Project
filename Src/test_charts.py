import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import charts


def make_chart(**overrides) -> dict:
    chart = {
        "filename": "Test_Song",
        "display_name": "Test Song",
        "audio": "test.mp3",
        "bpm": 120,
        "beats": 4,
        "charts": {
            "easy": [
                {"beat": 1, "length": 0, "lane": 0},
                {"beat": 2, "length": 0, "lane": 1},
            ],
            "hard": [],
        },
    }
    chart.update(overrides)
    return chart


class TempAssetsTestCase(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.songs_dir = self.root / "Songs"
        self.charts_dir = self.root / "Chart Files"
        self.songs_dir.mkdir()
        self.charts_dir.mkdir()

        for name, path in (
            ("SONGS_DIR", self.songs_dir),
            ("CHARTS_DIR", self.charts_dir),
        ):
            patcher = patch.object(charts, name, path)
            patcher.start()
            self.addCleanup(patcher.stop)

        # Start every test with an empty cache and restore it afterwards
        patcher = patch.dict(charts._cached_charts, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_chart(self, name: str, data: dict | None = None) -> Path:
        path = self.charts_dir / f"{name}.json"
        path.write_text(
            json.dumps(data if data is not None else make_chart(filename=name)),
            encoding="utf-8",
        )
        return path


class TestPaths(unittest.TestCase):

    def test_assets_dir_is_next_to_the_code_folder(self):
        expected = Path(charts.__file__).parent.parent / "Assets"
        self.assertEqual(charts.ASSETS_DIR, expected)

    def test_songs_and_charts_dirs_live_in_assets(self):
        self.assertEqual(charts.SONGS_DIR, charts.ASSETS_DIR / "Songs")
        self.assertEqual(charts.CHARTS_DIR, charts.ASSETS_DIR / "Chart Files")


class TestFindSong(TempAssetsTestCase):
    """find_song matches an exact file name in the Songs folder."""

    def test_returns_path_of_existing_song(self):
        (self.songs_dir / "track.mp3").write_bytes(b"audio")
        self.assertEqual(charts.find_song("track.mp3"), self.songs_dir / "track.mp3")

    def test_returns_none_when_missing(self):
        self.assertIsNone(charts.find_song("nope.mp3"))

    def test_returns_none_for_empty_folder(self):
        self.assertIsNone(charts.find_song("track.mp3"))

    def test_requires_the_full_file_name(self):
        (self.songs_dir / "track.mp3").write_bytes(b"audio")
        self.assertIsNone(charts.find_song("track"))

    def test_picks_the_right_file_among_several(self):
        for name in ("a.mp3", "b.mp3", "c.mp3"):
            (self.songs_dir / name).write_bytes(b"audio")
        self.assertEqual(charts.find_song("b.mp3"), self.songs_dir / "b.mp3")

    def test_ignores_folders_with_the_same_name(self):
        (self.songs_dir / "track.mp3").mkdir()
        self.assertIsNone(charts.find_song("track.mp3"))

    def test_missing_songs_folder_raises(self):
        with patch.object(charts, "SONGS_DIR", self.root / "does_not_exist"):
            with self.assertRaises(FileNotFoundError):
                charts.find_song("track.mp3")


class TestGetChartFile(TempAssetsTestCase):
    """get_chart_file looks up <name>.json in the Chart Files folder."""

    def test_returns_path_of_existing_chart(self):
        path = self.write_chart("SRGS1")
        self.assertEqual(charts.get_chart_file("SRGS1"), path)

    def test_returns_none_when_missing(self):
        self.assertIsNone(charts.get_chart_file("missing"))

    def test_name_must_not_include_extension(self):
        self.write_chart("SRGS1")
        self.assertIsNone(charts.get_chart_file("SRGS1.json"))

    def test_ignores_non_json_files(self):
        (self.charts_dir / "SRGS1.txt").write_text("{}")
        self.assertIsNone(charts.get_chart_file("SRGS1"))

    def test_ignores_folders_named_like_charts(self):
        (self.charts_dir / "SRGS1.json").mkdir()
        self.assertIsNone(charts.get_chart_file("SRGS1"))

    def test_name_is_converted_to_a_string(self):
        path = self.write_chart("7")
        self.assertEqual(charts.get_chart_file(7), path)

    def test_names_with_spaces_work(self):
        path = self.write_chart("My Song")
        self.assertEqual(charts.get_chart_file("My Song"), path)

    def test_missing_charts_folder_raises(self):
        with patch.object(charts, "CHARTS_DIR", self.root / "does_not_exist"):
            with self.assertRaises(FileNotFoundError):
                charts.get_chart_file("SRGS1")


class TestGetChartData(TempAssetsTestCase):
    """get_chart_data reads a chart from disk and caches it."""

    def test_reads_chart_from_disk(self):
        expected = make_chart(filename="SRGS1")
        self.write_chart("SRGS1", expected)
        self.assertEqual(charts.get_chart_data("SRGS1"), expected)

    def test_returns_none_when_chart_is_missing(self):
        self.assertIsNone(charts.get_chart_data("missing"))

    def test_missing_chart_is_not_cached(self):
        charts.get_chart_data("late")
        self.assertNotIn("late", charts._cached_charts)
        # Once the file shows up, it can be loaded
        self.write_chart("late")
        self.assertIsNotNone(charts.get_chart_data("late"))

    def test_chart_is_cached_after_first_read(self):
        data = charts.get_chart_data(self._written("SRGS1"))
        self.assertIs(charts._cached_charts["SRGS1"], data)

    def test_second_read_comes_from_the_cache(self):
        path = self.write_chart("SRGS1")
        first = charts.get_chart_data("SRGS1")
        path.unlink()  # gone from disk, still cached
        self.assertIs(charts.get_chart_data("SRGS1"), first)

    def test_cache_hit_does_not_touch_the_disk(self):
        charts._cached_charts["cached"] = make_chart()
        with patch.object(charts, "get_chart_file") as lookup:
            charts.get_chart_data("cached")
        lookup.assert_not_called()

    def test_cached_edits_are_seen_by_later_reads(self):
        # The editor changes the cached dictionary in place
        data = charts.get_chart_data(self._written("SRGS1"))
        data["bpm"] = 999
        self.assertEqual(charts.get_chart_data("SRGS1")["bpm"], 999)

    def test_charts_are_cached_separately(self):
        self.write_chart("one", make_chart(bpm=100))
        self.write_chart("two", make_chart(bpm=200))
        self.assertEqual(charts.get_chart_data("one")["bpm"], 100)
        self.assertEqual(charts.get_chart_data("two")["bpm"], 200)

    def test_reads_unicode_text(self):
        path = self.charts_dir / "uni.json"
        path.write_text(
            json.dumps(make_chart(display_name="Café ♪ 日本語"), ensure_ascii=False),
            encoding="utf-8",
        )
        self.assertEqual(
            charts.get_chart_data("uni")["display_name"], "Café ♪ 日本語"
        )

    def test_invalid_json_raises_and_is_not_cached(self):
        (self.charts_dir / "broken.json").write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            charts.get_chart_data("broken")
        self.assertNotIn("broken", charts._cached_charts)

    def _written(self, name: str) -> str:
        self.write_chart(name)
        return name


class TestGetSongNameAndBpm(TempAssetsTestCase):
    """get_song_name and get_bpm read single fields from a chart."""

    def test_get_song_name_returns_the_filename_field(self):
        self.write_chart(
            "SRGS1", make_chart(filename="SRGS1", display_name="Pretty Name")
        )
        self.assertEqual(charts.get_song_name("SRGS1"), "SRGS1")

    def test_get_song_name_returns_none_for_missing_chart(self):
        self.assertIsNone(charts.get_song_name("missing"))

    def test_get_bpm_returns_the_bpm(self):
        self.write_chart("SRGS1", make_chart(bpm=143.5))
        self.assertEqual(charts.get_bpm("SRGS1"), 143.5)

    def test_get_bpm_returns_none_for_missing_chart(self):
        self.assertIsNone(charts.get_bpm("missing"))


class TestBeatTimeConversion(unittest.TestCase):
    """Beats start at 1, so beat 1 is time 0."""

    def test_first_beat_is_time_zero(self):
        self.assertEqual(charts.beat_to_seconds(1, 120), 0)

    def test_known_values(self):
        cases = (
            (2, 120, 0.5),
            (3, 120, 1.0),
            (5, 60, 4.0),
            (1.5, 120, 0.25),
            (9, 240, 2.0),
        )
        for beat, bpm, expected in cases:
            with self.subTest(beat=beat, bpm=bpm):
                self.assertAlmostEqual(charts.beat_to_seconds(beat, bpm), expected)

    def test_seconds_to_beat_known_values(self):
        cases = (
            (0, 120, 1.0),
            (0.5, 120, 2.0),
            (4, 60, 5.0),
            (1, 240, 5.0),
        )
        for seconds, bpm, expected in cases:
            with self.subTest(seconds=seconds, bpm=bpm):
                self.assertAlmostEqual(charts.seconds_to_beat(seconds, bpm), expected)

    def test_faster_bpm_means_less_time_per_beat(self):
        self.assertLess(
            charts.beat_to_seconds(5, 200), charts.beat_to_seconds(5, 100)
        )

    def test_conversions_are_inverses_of_each_other(self):
        for bpm in (60, 95.5, 120, 175, 300):
            for beat in (1, 1.25, 2, 7.5, 33.333):
                with self.subTest(bpm=bpm, beat=beat):
                    seconds = charts.beat_to_seconds(beat, bpm)
                    self.assertAlmostEqual(
                        charts.seconds_to_beat(seconds, bpm), beat
                    )

    def test_before_the_first_beat_is_negative_time(self):
        self.assertLess(charts.beat_to_seconds(0, 120), 0)

    def test_zero_bpm_raises(self):
        with self.assertRaises(ZeroDivisionError):
            charts.beat_to_seconds(2, 0)


class TestGetChartNotes(unittest.TestCase):
    """get_chart_notes returns a difficulty's notes without duplicates."""

    def setUp(self):
        self.data = make_chart()

    def test_returns_notes_for_the_difficulty(self):
        self.assertEqual(
            charts.get_chart_notes(self.data, "easy"), self.data["charts"]["easy"]
        )

    def test_returns_none_for_unknown_difficulty(self):
        self.assertIsNone(charts.get_chart_notes(self.data, "expert"))

    def test_difficulty_names_are_case_sensitive(self):
        self.assertIsNone(charts.get_chart_notes(self.data, "Easy"))

    def test_empty_chart_returns_empty_list(self):
        self.assertEqual(charts.get_chart_notes(self.data, "hard"), [])

    def test_removes_notes_with_same_lane_and_beat(self):
        self.data["charts"]["easy"] = [
            {"beat": 3, "length": 0, "lane": 2},
            {"beat": 3, "length": 0, "lane": 2},
            {"beat": 3, "length": 0, "lane": 2},
        ]
        self.assertEqual(len(charts.get_chart_notes(self.data, "easy")), 1)

    def test_keeps_the_first_of_two_duplicates(self):
        first = {"beat": 3, "length": 1.5, "lane": 2}
        second = {"beat": 3, "length": 0, "lane": 2}
        self.data["charts"]["easy"] = [first, second]
        result = charts.get_chart_notes(self.data, "easy")
        self.assertEqual(result, [first])

    def test_same_beat_in_different_lanes_is_kept(self):
        self.data["charts"]["easy"] = [
            {"beat": 3, "length": 0, "lane": 0},
            {"beat": 3, "length": 0, "lane": 1},
        ]
        self.assertEqual(len(charts.get_chart_notes(self.data, "easy")), 2)

    def test_same_lane_on_different_beats_is_kept(self):
        self.data["charts"]["easy"] = [
            {"beat": 3, "length": 0, "lane": 0},
            {"beat": 4, "length": 0, "lane": 0},
        ]
        self.assertEqual(len(charts.get_chart_notes(self.data, "easy")), 2)

    def test_whole_and_decimal_beats_count_as_the_same_beat(self):
        self.data["charts"]["easy"] = [
            {"beat": 3, "length": 0, "lane": 0},
            {"beat": 3.0, "length": 0, "lane": 0},
        ]
        self.assertEqual(len(charts.get_chart_notes(self.data, "easy")), 1)

    def test_keeps_the_original_order(self):
        notes = [
            {"beat": 5, "length": 0, "lane": 3},
            {"beat": 1, "length": 0, "lane": 0},
            {"beat": 3, "length": 0, "lane": 2},
        ]
        self.data["charts"]["easy"] = notes
        self.assertEqual(charts.get_chart_notes(self.data, "easy"), notes)

    def test_does_not_modify_the_chart_data(self):
        self.data["charts"]["easy"] = [
            {"beat": 3, "length": 0, "lane": 2},
            {"beat": 3, "length": 0, "lane": 2},
        ]
        before = copy.deepcopy(self.data)
        charts.get_chart_notes(self.data, "easy")
        self.assertEqual(self.data, before)

    def test_returns_a_new_list(self):
        result = charts.get_chart_notes(self.data, "easy")
        self.assertIsNot(result, self.data["charts"]["easy"])


class TestGetChartNotesFromName(TempAssetsTestCase):
    """get_chart_notes_from_name combines file loading and note lookup."""

    def test_returns_notes_for_a_song_and_difficulty(self):
        data = make_chart(filename="SRGS1")
        self.write_chart("SRGS1", data)
        self.assertEqual(
            charts.get_chart_notes_from_name("SRGS1", "easy"),
            data["charts"]["easy"],
        )

    def test_returns_none_for_missing_song(self):
        self.assertIsNone(charts.get_chart_notes_from_name("missing", "easy"))

    def test_returns_none_for_missing_difficulty(self):
        self.write_chart("SRGS1")
        self.assertIsNone(charts.get_chart_notes_from_name("SRGS1", "expert"))

    def test_removes_duplicate_notes(self):
        data = make_chart(filename="dupes")
        data["charts"]["easy"] = [
            {"beat": 2, "length": 0, "lane": 1},
            {"beat": 2, "length": 0, "lane": 1},
        ]
        self.write_chart("dupes", data)
        self.assertEqual(len(charts.get_chart_notes_from_name("dupes", "easy")), 1)


class TestSaveChartFile(TempAssetsTestCase):
    """save_chart_file writes a chart into the Chart Files folder."""

    def test_creates_a_new_chart_file(self):
        charts.save_chart_file(make_chart(filename="New_Song"))
        self.assertTrue((self.charts_dir / "New_Song.json").is_file())

    def test_saved_file_contains_the_chart(self):
        data = make_chart(filename="New_Song")
        charts.save_chart_file(data)
        saved = json.loads((self.charts_dir / "New_Song.json").read_text("utf-8"))
        self.assertEqual(saved, data)

    def test_overwrites_an_existing_chart(self):
        self.write_chart("Song", make_chart(filename="Song", bpm=100))
        charts.save_chart_file(make_chart(filename="Song", bpm=175))

        saved = json.loads((self.charts_dir / "Song.json").read_text("utf-8"))
        self.assertEqual(saved["bpm"], 175)
        self.assertEqual(len(list(self.charts_dir.glob("*.json"))), 1)

    def test_saved_chart_can_be_loaded_again(self):
        data = make_chart(filename="Round_Trip")
        charts.save_chart_file(data)
        self.assertEqual(charts.get_chart_data("Round_Trip"), data)

    def test_round_trip_keeps_unicode_text(self):
        data = make_chart(filename="Uni", display_name="Café ♪ 日本語")
        charts.save_chart_file(data)
        charts.clear_cached_chart("Uni")
        self.assertEqual(
            charts.get_chart_data("Uni")["display_name"], "Café ♪ 日本語"
        )

    def test_round_trip_keeps_notes_and_null_audio(self):
        data = make_chart(filename="Notes", audio=None)
        data["charts"]["normal"] = [{"beat": 1.25, "length": 0.5, "lane": 3}]
        charts.save_chart_file(data)
        self.assertEqual(charts.get_chart_data("Notes"), data)

    def test_file_is_indented_with_four_spaces(self):
        charts.save_chart_file(make_chart(filename="Pretty"))
        text = (self.charts_dir / "Pretty.json").read_text("utf-8")
        self.assertIn('\n    "filename": "Pretty"', text)

    def test_does_not_write_outside_the_charts_folder(self):
        charts.save_chart_file(make_chart(filename="Song"))
        self.assertEqual(list(self.songs_dir.iterdir()), [])
        self.assertEqual(
            {p.name for p in self.root.iterdir()}, {"Songs", "Chart Files"}
        )

    def test_missing_charts_folder_raises(self):
        with patch.object(charts, "CHARTS_DIR", self.root / "does_not_exist"):
            with self.assertRaises(FileNotFoundError):
                charts.save_chart_file(make_chart(filename="Song"))


class TestClearCachedChart(TempAssetsTestCase):
    """clear_cached_chart forgets one chart so it is re-read from disk."""

    def test_removes_the_chart_from_the_cache(self):
        charts._cached_charts["Song"] = make_chart()
        charts.clear_cached_chart("Song")
        self.assertNotIn("Song", charts._cached_charts)

    def test_unknown_name_does_nothing(self):
        charts.clear_cached_chart("never_loaded")  # must not raise
        self.assertEqual(charts._cached_charts, {})

    def test_other_charts_stay_cached(self):
        charts._cached_charts["a"] = make_chart()
        charts._cached_charts["b"] = make_chart()
        charts.clear_cached_chart("a")
        self.assertEqual(list(charts._cached_charts), ["b"])

    def test_next_read_comes_from_disk(self):
        self.write_chart("Song", make_chart(filename="Song", bpm=100))
        charts.get_chart_data("Song")["bpm"] = 999  # unsaved in-memory edit
        charts.clear_cached_chart("Song")
        self.assertEqual(charts.get_chart_data("Song")["bpm"], 100)

    def test_picks_up_changes_made_on_disk(self):
        self.write_chart("Song", make_chart(filename="Song", bpm=100))
        charts.get_chart_data("Song")
        self.write_chart("Song", make_chart(filename="Song", bpm=150))
        charts.clear_cached_chart("Song")
        self.assertEqual(charts.get_chart_data("Song")["bpm"], 150)


if __name__ == "__main__":
    unittest.main()