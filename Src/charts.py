"""Helpers for locating songs and reading chart data."""

import json
from pathlib import Path
from typing import TypeAlias, TypedDict

ASSETS_DIR = Path(__file__).parent.parent / "Assets"
SONGS_DIR = ASSETS_DIR / "Songs"
CHARTS_DIR = ASSETS_DIR / "Chart Files"


class ChartNote(TypedDict):
    """Data for a single note in a chart."""

    beat: float
    length: float
    lane: int


class ChartFile(TypedDict):
    """Dictionary structure for a chart JSON."""

    filename: str
    display_name: str
    audio: str | None
    bpm: float
    beats: int
    charts: dict[str, list[ChartNote]]


Charts: TypeAlias = dict[str, ChartFile | None]


_cached_charts: Charts = {}


def find_song(name: str) -> Path | None:
    """Return the mp3 file for a given track name."""
    for file in SONGS_DIR.iterdir():
        if file.is_file() and file.name == name:
            return file
    return None


def get_chart_file(name: str) -> Path | None:
    """Return the chart file for a given song name."""
    for file in CHARTS_DIR.iterdir():
        if file.is_file() and file.name == str(name) + ".json":
            return file
    return None


def get_chart_data(name: str) -> ChartFile | None:
    """Read and cache a chart file for a song."""
    if name in _cached_charts:
        return _cached_charts[name]

    chart = get_chart_file(name)
    if chart is None:
        return None

    with open(chart, "r", encoding="utf-8") as file:
        data = json.load(file)
    _cached_charts[name] = data
    return data


def get_song_name(name: str) -> str | None:
    """Return the display name of a song if it exists."""
    data = get_chart_data(name)
    if data is None:
        return None
    return data["filename"]


def get_bpm(name: str) -> float | None:
    """Return the BPM for a song from its name."""
    data = get_chart_data(name)
    if data is None:
        return None
    return data["bpm"]


def beat_to_seconds(beat: float, bpm: float) -> float:
    """Convert a beat position to seconds."""
    return (beat - 1) * 60 / bpm


def seconds_to_beat(seconds: float, bpm: float) -> float:
    """Convert seconds to beat position."""
    return seconds * bpm / 60 + 1


def get_chart_notes(
        data: ChartFile, difficulty: str
        ) -> list[ChartNote] | None:
    """Return the chart notes for the Chart File."""

    if difficulty in data["charts"]:
        beat_chart = data["charts"][difficulty]
        second_chart: list[ChartNote] = []

        seen: list[tuple[int, float]] = []
        for note in beat_chart:
            x = (note["lane"], note["beat"])
            if x in seen:
                continue
            seen.append(x)
            second_chart.append(note)

        return second_chart
    return None


def get_chart_notes_from_name(name: str, difficulty: str):
    """Return chart notes from name"""
    data = get_chart_data(name)
    if data is None:
        return None
    return get_chart_notes(data, difficulty)


def save_chart_file(chart_file: ChartFile):
    """Save chart file into json."""
    path = get_chart_file(chart_file["filename"])
    if path is None:
        path = CHARTS_DIR / f'{chart_file["filename"]}.json'
    with open(path, "w", encoding="utf-8") as file:
        json.dump(chart_file, file, indent=4)


def clear_cached_chart(name: str):
    """Forget a cached chart so the next read comes from disk."""
    _cached_charts.pop(name, None)
