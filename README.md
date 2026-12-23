# Ekphon

Ekphon is a plain-text notation for how a text is to be spoken. It aims to do for speech what
[LilyPond](https://lilypond.org/) source does for music: people can read it, write it and edit it in any text
editor, and programs can parse it.

Ordinary writing records the words and leaves out most of the delivery. "She ate the banana" can answer "What
happened?", "Who ate it?" or "Did she eat the apple?", and each answer sounds different. Ekphon writes the
difference down: which word stands out, where the voice rises and falls and how far, where it pauses, how loud and
how fast it is, and in what accent. It can also say what the speaker means by it.

```
! it was the banana, not the apple
^ .         .     .     #2**^4_5:1.25
> She       ate   the   banana.
```

The line starting with `>` is the text, left exactly as it was. The line starting with `!` gives the intention, in
ordinary words. The line starting with `^` directs the delivery, with one entry for each word in order. A `.` asks
for nothing. The entry for "banana" has four parts:

| Part | Meaning |
|---|---|
| `#2` | on the second syllable, |
| `**` | put the main prominence of the phrase; |
| `^4_5` | rise 4 semitones, then fall 5; |
| `:1.25` | make the syllable a quarter longer. |

This is "She ate the BANANA", said to someone who thought it was the apple.

## What you can write

| To direct | Write, for example |
|---|---|
| Intention | `! cannot believe it`, on a line of its own: what the speaker means or feels |
| Prominence | `*` prominent, `**` the most prominent in its group, `*0` not prominent |
| Pitch level | `+2`, `-3`: semitones above or below the speaker's key |
| Pitch movement | `^` rise, `_` fall, `^_` rise then fall, `^4_5` with sizes, `^0` flat |
| Length | `:1.25` a quarter longer |
| Grouping and pauses | `\|` a break with more to come, `\|\|` a final break, `\|250` with 250 ms of silence |
| Loudness | `\p`, `\f`, and `\<` ... `\!` for a crescendo, as in music |
| Tempo | `\tempo 0.8`, `\accel`, `\rit` |
| Register and voice quality | `\register +4`, `\quality breathy` |
| Pronunciation | `@en-GB` this word in another accent, `/ˈrɛdɪŋ/` this word in IPA |
| Language and voice | `\lang fr`, `\voice NAME` |

You choose how much to write. `^_` asks for a rise and a fall and leaves their sizes to the reader, `^4_5` sets the
sizes, and `^4[25%]_5` also puts the peak a quarter of the way through. Anything you leave out is the reader's choice.

## How it works

- **The text is never mixed with the marks.** Directions stand on their own line and are matched to the words by
  order, so the text needs no escaping and can be recovered from the score.
- **Defaults first, then exceptions.** A header can set the voice, key, accent, tempo and loudness, like a key
  signature. Marks on a word depart from those defaults, like accidentals.
- **Pitch is relative.** It is counted in semitones from the speaker's own key, so a high and a low voice can perform
  the same score.
- **Every mark has a test.** Some tests are measurements (semitones, milliseconds, decibels) and some are a listener's
  judgement. A recording can therefore be transcribed, and a performance checked against its score.
- **What is asked goes above the text, what happened below.** Above are the intention (`!`) and the directions (`^`).
  Below are what was measured (`_`) and what a listener took it to mean (`"`). Where intention and marks disagree, the
  marks win.

Existing systems do parts of this. SSML instructs speech synthesisers, and ToBI and its relatives describe recorded
speech. We have not found one that people can comfortably read and write and that serves both purposes.
[`design/prior-art.md`](design/prior-art.md) lists what was compared.

## Status

**Experimental: draft 0.7 of the notation, and two prototype tools.** The notation may still change.

- **Language:** the first target is English in a General American accent. There are design notes for other languages
  and scripts, but nothing is implemented for them.
- **Tools:** they handle part of the notation, on short sentences. There is no parser for the whole of it yet, and no
  speech synthesiser accepts it.
- **Evidence:** it has not yet been shown that a score carries a reading from one recording to another. A listening
  test for this is planned. The tolerances in the tests are provisional.

[`ROADMAP.md`](ROADMAP.md) says what comes next, and [`CHANGELOG.md`](CHANGELOG.md) what has changed.

## The tools

- **`tools/observe.py`** measures recordings of a text and writes the pitch levels, movements and lengths it finds
  as a score.
- **`tools/perform.py`** changes the pitch and timing of a recording to follow a score, then measures the result and
  reports whether each target was met.

They need Python, [eSpeak NG](https://github.com/espeak-ng/espeak-ng) (the `espeak-ng` command) and these packages.
The versions are the ones tested, with Python 3.12 on Linux. No GPU is needed.

```bash
pip install torch==2.7.1 torchaudio==2.7.1 --index-url https://download.pytorch.org/whl/cpu
pip install numpy praat-parselmouth==0.4.7
```

The first run downloads a speech model of about 360 MB (wav2vec 2.0, English).

```bash
# Transcribe: the first recording is a neutral reading, which sets the key and the normal durations
python tools/observe.py "She ate the banana." takes/banana1.wav takes/banana2.wav

# Perform: the recording to change, the neutral reading, then MARKS, a direction line without its leading "^ "
python tools/perform.py "She ate the banana." takes/banana1.wav takes/banana1.wav "MARKS" out.wav

# Check that the tools work here
python tools/observe.py --selftest
python tools/perform.py --selftest
```

Current limits:

- They use the marks of draft 0.5, so movements need sizes: `^4_5`, not `^_`.
- `perform.py` plays prominence, level, movement and length, with `#n` and `\sempre`. It refuses any other mark and
  names it.
- `observe.py` does not write prominence, which is a listener's judgement. Where its own cross-checks disagree, it
  leaves the value out and says so.
- Numbers must be spelled out in the text.
- The pitch range searched, 60 to 300 Hz, suits a male voice. It is set at the top of `tools/observe.py`.

## Documents

| File | Contents |
|---|---|
| [`SPEC.md`](SPEC.md) | the notation in full: layout, marks, grammar and tests |
| [`ROADMAP.md`](ROADMAP.md) | the stages of the project and the open problems |
| [`CHANGELOG.md`](CHANGELOG.md) | what changed in each draft |
| [`design/`](design) | prior art, other languages and scripts, a prototype for reading books aloud |
| [`tests/cases.md`](tests/cases.md) | readings the notation must be able to express |
| [`takes/`](takes/README.md) | five recordings of "She ate the banana.", each answering a different question |

## Name

From *ekphonetic notation*, the medieval signs written over texts to guide reading them aloud.

## Licence

The [MIT License](LICENSE) covers Ekphon's original code, specification and documentation. Dependencies and model
weights have their own licences.

Both tools import [Parselmouth](https://pypi.org/project/praat-parselmouth/), licensed under GPLv3 or later. If you
distribute a combined program incorporating Parselmouth, follow the
[GPL's distribution and source requirements](https://opensource.org/license/gpl-3.0) for that program. The notation
can be implemented independently, without Parselmouth.
