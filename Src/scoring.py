"""Scoring logic for the game."""

from note import Note

TIMING_RANGES: dict[str, float] = {
    "perfect": 0.04,
    "great": 0.08,
    "good": 0.14,
    "bad": 0.20,
}

ACCURACY_SCORES: dict[str, int] = {
    "perfect": 300,
    "great": 150,
    "good": 50,
    "bad": 15,
    "miss": 0,
}


def get_accuracy(note: Note, hit_time: float) -> str:
    """Determine the timing quality for a note hit."""
    note_time = note.hit_time
    timing = hit_time - note_time

    offset = abs(timing)
    if offset <= TIMING_RANGES["perfect"]:
        return "perfect"
    if offset <= TIMING_RANGES["great"]:
        return "great"
    if offset <= TIMING_RANGES["good"]:
        return "good"
    if offset <= TIMING_RANGES["bad"]:
        return "bad"
    return "miss"


def get_accuracy_score(accuracy: str) -> int:
    """Return the score for accuracy level."""
    return ACCURACY_SCORES[accuracy]


class Score:
    """Track combo, accuracy, and score points."""

    def __init__(self):
        """Initialize the score tracker."""
        self.__points: int = 0
        self.__max_combo: int = 0
        self.__combo: int = 0
        self.__accuracy: dict[str, int] = {
            "miss": 0,
            "bad": 0,
            "good": 0,
            "great": 0,
            "perfect": 0,
        }
        self.__letter_grade: str = "F"
        self.__percent_grade: float = 1.0

    @property
    def points(self):
        """Return the accumulated score."""
        return self.__points

    @property
    def combo(self):
        """Return the current combo."""
        return self.__combo

    @property
    def accuracy(self):
        """Return hit counts by accuracy."""
        return self.__accuracy

    @property
    def letter_grade(self):
        """Return the current letter grade."""
        return self.__letter_grade

    @property
    def percent_grade(self):
        """Return the current percentage grade."""
        return self.__percent_grade

    def __update_combo(self, amount: int = 1):
        """Grow the current combo and track the longest one."""
        self.__combo += amount
        self.__max_combo = max(self.__max_combo, self.__combo)

    def __update_grade_percentage(self) -> float:
        """Update and return the overall percentage."""
        temp_score: float = 0
        max_score: float = 0
        for name, num in self.__accuracy.items():
            temp_score += get_accuracy_score(name) * num
            max_score += get_accuracy_score("perfect") * num

        self.__percent_grade = temp_score / max_score
        return self.__percent_grade

    def __update_letter_grade(self) -> str:
        """Update the letter grade based on the current percentage."""
        percent = self.__update_grade_percentage()
        if percent < 0.6:
            self.__letter_grade = "F"
        elif percent < 0.7:
            self.__letter_grade = "D"
        elif percent < 0.8:
            self.__letter_grade = "C"
        elif percent < 0.9:
            self.__letter_grade = "B"
        elif percent < 0.97:
            self.__letter_grade = "A"
        elif percent < 1:
            self.__letter_grade = "S"
        else:
            self.__letter_grade = "SS"

        return self.__letter_grade

    def add_hit(self, accuracy: str):
        """Add hit to score data."""
        self.__accuracy[accuracy] += 1
        if accuracy in {"miss", "bad"}:
            self.__combo = 0
        else:
            self.__update_combo()
        self.__update_letter_grade()
        self.__points += int(
            get_accuracy_score(accuracy) * min(10, max(1, self.__combo))
        )

    def score_hit(self, note: Note, hit_time: float):
        """Calculate accuracy of note hit and add it."""
        accuracy = get_accuracy(note, hit_time)
        self.add_hit(accuracy)
