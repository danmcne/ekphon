# Changelog

Notable changes to the notation and its tools, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/). Version numbers are those of the notation in `SPEC.md`; a score
declares its version, and each tool states the version it uses.

## [Unreleased]

### Changed

- The README introduces the whole project, for readers new to it.
- The plan is now `ROADMAP.md`, without the working notes it used to hold.
- `tools/perform.py` gives short pitch turns more time to survive filtering. Both lost turns on the neutral
  recording now pass. Some transfers still miss their pitch targets.
- P1 reports a range for durations with inferred boundaries and checks voicing separately from word alignment.
  The alignment check now compares midpoints after stretching the gap between word cores.
- For short turns that straight ramps can lose, P1 can briefly hold the opening, turn and final pitch.
- Playback checks display timing in milliseconds so that small misses are visible.

### Added

- **The intention line.** `! cannot believe it` above the directions says what the speaker means or feels. It stays in
  force until the next one. The marks win where the two disagree. This makes the draft 0.7.
- This changelog.
- The five test recordings of "She ate the banana.", in `takes/`.

## [0.6] - 2026-12-21

### Added

- **Movements without sizes.** `^_` asks for a rise and a fall and leaves both sizes to the reader. One leg can be
  sized alone: `^4_`, `^_5`.
- **The time of a turn.** `^4[25%]_5` puts the peak a quarter of the way through the movement.
- **A formal grammar** for the pitch part of an entry, with the errors a reader must report.
- **Tests for the shape of a movement and for the time of its turn**, with worked examples for checking an
  implementation.
- **Uncertainty in observations:** `^4±0.3_5±0.4`, `^4[25±3%]_5`.
- **A definition of reliable pitch:** octave errors repaired, a running median, and very short voiced stretches left out.
- **`tools/observe.py`**, which measures recordings and writes them as observation lines.
- **`tools/perform.py`**, which plays part of the notation on a recording and checks the result.
- **`planted.yaml`**, a list of deliberate mistakes that the tools' self-tests must catch.
- The MIT licence.

### Changed

- **A word's pitch level is measured where its stressed vowel begins**, as the median of the first 30 ms of voicing.
  Draft 0.5 measured it at the vowel's centre, which missed words that start high and fall at once. Movements are
  measured from the same point.
- **A single arrow now constrains the shape.** A rise of 5 semitones followed by a fall of 2 met `^3` in 0.5, which
  looked only at the end point, and fails it in 0.6. Scores marked 0.5 keep the 0.5 tests.
- **`\range` is tested against the same passage read without marks**, not against the range in the header.
- The design notes for other languages were revised: tones, dividing text without spaces into words, and
  right-to-left scripts.

### Known problems

- The tools still use the 0.5 marks.
- `tools/perform.py` can lose a small turn, and its timing check is unreliable where words run together. See
  `ROADMAP.md`.

## [0.5] - 2026-12-19

The first draft in this repository.

### Added

- **The notation:** untouched text lines, with directions above them and observations and interpretations below. Marks
  for prominence, pitch level and movement, length, breaks and pauses, loudness, tempo, register, voice quality,
  pronunciation, language and voice, most with a stated test.
- Design notes on prior art, on other languages and scripts, and on a first prototype for reading books aloud.
- Thirteen readings that the notation must be able to express, and the script for the test recordings.
