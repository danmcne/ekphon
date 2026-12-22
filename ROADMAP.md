# Roadmap

The aim is a standard notation for prosody that people can write and read, and that programs can check and perform.
The notation comes first. Programs that perform it are a way to test it, and later to use it.

The work goes in stages. Each answers a question that later stages depend on. What has already changed is in
[`CHANGELOG.md`](CHANGELOG.md).

| Stage | Question | State |
|---|---|---|
| 1. On paper | Can the readings people care about be told apart in writing? | Draft 0.6 written |
| 2. Transfer | Does a score carry a reading to another recording? | **In progress**; listening test on hold |
| 3. Clarity | Can two people implement the notation from the document alone? | Not started |
| 4. Speech synthesis | Can an existing synthesiser follow a score? | Not started |
| 5. Direction | Can a program that has read the whole book write useful directions? | Not started |
| 6. Trained performer | Does a synthesiser trained on scores follow them better? | Only if 2 and 4 show the need |
| 7. Standard | Can others use it and exchange scores? | Not started |

## Next

1. Solve the two playback problems below.
2. Run the listening test of stage 2.
3. Move the tools from the 0.5 marks to 0.6.

### Problem 1: small turns are lost in playback

`tools/perform.py` was given scores measured from two readings of "She ate the banana.", one stressing "she" and one
an incredulous question, and played them on a neutral recording. Each lost a turn: the rise before the fall on "she"
in the first, and the dip before the rise on "ate" in the second. The large final rise of the question passed.
Holding each turning point for three pitch frames recovered both turns on the neutral recording but caused misses on
others, so it was not adopted.

### Problem 2: a timing failure does not show what failed

Both scores also missed timing targets. Some of these misses come from the measurement. Where there is no pause, the
aligner puts the boundary between two words at the middle of the gap between their cores. The performer stretches each
half of the gap by its own word's factor. For a gap of length *g* and factors *f* and *h*, the middle of the stretched
gap lies *g*(*h* − *f*)/4 later than the mapped boundary, so even perfect playback can fail the 30 ms check.

After "she" the gap was about 323 ms and the factors 1.69 and 0.71. This predicts a boundary about 79 ms early; it was
measured about 91 ms early. The last and first voiced frames around the gaps checked were all within 15 ms of their
expected times. This supports the retiming itself, but voicing cannot locate a word boundary inside a gap.

The question to settle is how to judge a word's duration when its boundary is inferred. The tolerances stay as they are
until then. Stretching gaps differently, or putting all the extra time into vowels, caused other misses.

## Stages

### 1. On paper

The draft covers the thirteen readings in [`tests/cases.md`](tests/cases.md). Still open:

- The comparison with SSML rests on summaries. It has to be checked against the text of SSML 1.1.
- The open points in section 13 of [`SPEC.md`](SPEC.md).

### 2. Does a score carry the reading?

Five readings of one sentence, each answering a different question ([`takes/README.md`](takes/README.md)), are
transcribed automatically and also scored by hand from the text alone. Both kinds of score are then played on the same
recording and on the others. A listener who does not know which clip is which hears them beside the originals, the
originals resynthesised without change, and a score with its marks flattened. The listener says which question each
clip answers and, separately, which recording it resembles.

| What fails | What it means |
|---|---|
| The originals | The sentence is a bad test; replace it |
| The unchanged resynthesis | The performer damages the speech; repair it |
| Only the automatic scores | Check the measurements and the playback before the notation |
| Only the hand-written scores | Look at the directions and how they were realised |
| Both kinds of score | Check what was achieved, then consider extending the notation |

A few clips can expose a failure but cannot prove that the notation is sufficient. If the test passes, the measurements
are checked for reliability on a chapter of read speech, using two independent sets of tools.

### 3. Is the document clear?

The specification is frozen. Two readers and writers are built from it independently, without sight of each other's
code, and exchange scores the other has not seen. Agreement between programs does not show that people find the
notation usable, so that is tested or reported as untested.

### 4. A speech synthesiser that follows a score

The first candidate is WordVoice, an open model with controls for each word
([`design/wordvoice-prototype.md`](design/wordvoice-prototype.md)). An export to SSML goes with it and lists what SSML
cannot express. A failure here would count against the synthesiser, not the notation.

### 5. A program that directs

A language model reads a book first, then writes directions for its sentences. The test is whether knowing the book
helps: directions written with the right notes on the story, with the wrong notes, and with none are compared by ear.

### 6. A performer trained on scores

Only if existing synthesisers leave a demonstrated gap and automatic transcription is reliable. A small add-on to an
existing model would be trained on automatically scored audiobooks, then tested on books and readers it has not heard.

### 7. Toward a standard

Version 1 of the specification, with examples, conformance tests, reference tools and a transcribed corpus. This does
not depend on stages 4 to 6. The notation becomes a standard only if other people implement and use it.

## Languages

General American English first, then British English, then perhaps Italian. Other languages and scripts have
[design notes](design/other-languages.md), so that the notation does not rule them out.

## Rules for listening tests

- The listener does not know which clip is which, and the order is random.
- Some pairs are identical. If the listener hears differences there as large as elsewhere, the result is undecided.
- A result is repeated with the order reversed.
- "Can't tell" is always an allowed answer.
- Clips are matched for overall loudness, keeping the changes of loudness inside each.
