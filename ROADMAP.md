# Roadmap

The aim is a standard notation for prosody that people can write and read, and that programs can check and perform.
The notation comes first. Programs that perform it are a way to test it, and later to use it.

The work goes in stages. Each answers a question that later stages depend on. What has already changed is in
[`CHANGELOG.md`](CHANGELOG.md).

| Stage | Question | State |
|---|---|---|
| 1. On paper | Can the readings people care about be told apart in writing? | Draft 0.7 written |
| 2. Transfer | Does a score carry a reading to another recording? | Playback works in part; repairs set aside |
| 3. Clarity | Can two people implement the notation from the document alone? | Not started |
| 4. Speech synthesis | Can an existing synthesiser follow a score? | **In progress** |
| 5. Direction | Can a program that has read the whole book write useful directions? | Not started |
| 6. Trained performer | Does a synthesiser trained on scores follow them better? | Only if 2 and 4 show the need |
| 7. Standard | Can others use it and exchange scores? | Not started |

## Next

1. **Hear the five readings from a speech synthesiser.** The scores of section 10 of the specification go to
   WordVoice, translated by the rules in [`design/wordvoice-prototype.md`](design/wordvoice-prototype.md). A listener
   hears the clips unlabelled, mixed with plain readings, and says which question each one answers.
2. **Compare the two upper layers**, if the marks come through: a plain reading, the intention alone, the marks alone,
   and both. If the intention alone does as well, the marks matter mainly to people.
3. **Test the score on a person.** Someone reads unfamiliar lines aloud from the marks alone and says what they think
   is meant. That is set beside the intention, which they have not seen.
4. Move the tools from the 0.5 marks to 0.7.

Repairs to the playback tool P1 are set aside. None of the five hand-written scores failed on it. The failures left
in the automatic transfers are few, and the two that were traced come from Praat's resynthesis. The findings below are
kept for whoever needs P1 again.

### Playback checks

Of the 25 automatic transfers, 9 had at least one failure. All five existing directions in section 10 of the
specification were also played on take 1. None had a failure. Every clip in both sets had some undecided results.
The table counts checks, including P1's default levels and durations. Each leg of a turn counts separately.

| Scores | Check | Pass | Undecided | Fail |
|---|---|---:|---:|---:|
| Automatic | Pitch | 163 | 46 | 6 |
| Automatic | Word duration | 17 | 83 | 0 |
| Automatic | Alignment | 69 | 26 | 5 |
| Automatic | Voicing edges | 93 | 6 | 1 |
| Hand-written | Pitch | 24 | 4 | 0 |
| Hand-written | Word and syllable duration | 5 | 16 | 0 |
| Hand-written | Alignment | 20 | 0 | 0 |
| Hand-written | Voicing edges | 15 | 5 | 0 |

The voicing failure was on "the" when playing score 1 on take 2. P1 planned the onset at 1524 ms.
Autocorrelation put it at 1490 ms on the main cut and 1485 ms on the wide cut. Both cuts matched the same
voiced stretch. P1 now displays the main offset as 34.3 ms, making the miss against the 30 ms limit visible.

### Voicing at the edges of "she"

Four of the six remaining pitch misses are on "she". Two cases were checked with the original sound, overlap-add
resynthesis with the original pitch and timing, the score's pitch alone, its timing alone and both together.
The times below use the main alignment. Pitch-only playback plans the movement on the original clock.

- **Score 1 on take 3.** The score asks for a rise of 0.4 semitones. Autocorrelation put the last pitch of
  "she" at +4.23 semitones above the key in the source and +1.25 after unchanged resynthesis. It ended at
  −7.76 with pitch alone, −2.61 with timing alone and −7.86 with both. Cross-correlation also found the
  abrupt fall. The last two frames account for most of it.
- **Score 2 on take 4.** The target level is +7.7. Pitch alone gave +7.67 by both methods. With the duration
  tier alone, the opening was measured at 678 ms against a mapped 816 ms. With both changes the opening was
  measured at 677–682 ms and the level at +9.71. The pitch around the planned opening was close to +7.7.

P1 fixes Praat's random seed at 1 for repeatability. Repeating each full render with seed 1 gave identical
samples. With seeds 1, 2 and 3, the measured movement on take 3 was −7.80, −3.67 and −3.65 semitones. The
opening level on take 4 was +9.71, +7.68 and +10.03. These two cases show sensitivity to resynthesis.
They leave open how much of the effect a listener hears.

### Small turns in playback

P1 now allows time for a small turn to survive the pitch filter. It starts with a constant rate of pitch change.
For a rise followed by a fall, it estimates how long the pitch stays at least one semitone above the opening level
around the peak and how long it stays at least one semitone below the peak on the return. The same test applies
upside down to a dip. If the smaller leg falls short of a full filter window, P1 can move the turn towards the
middle. This estimate assumes continuous voicing and steady stretching within each leg.

If the pitch would still spend less than 30 ms near the peak or dip, P1 can hold the opening level, the
turn and the final pitch. It allows up to 25 ms at each end and 30 ms at the turn. It shortens the holds
together to leave at least 20 ms for the two ramps combined. It skips the holds if the turn would get
less than 20 ms or either leg is at or below the one-semitone threshold.

On the same development recordings, both legs passed for ten turns out of twenty, up from eight. All
previously passing checks still passed. For the question on take 2, the dip and return on "ate" both passed.
On take 3 both pitch methods found the dip. Autocorrelation measured a 2.15 semitone return by 917 ms.
Cross-correlation included two more frames and measured 5.71 semitones by 937 ms. The target was 2.2.
The return remains undecided. The short ramps have yet to be judged by ear.

#### Why moving the dip is insufficient

The question asks for a fall of 1.2 semitones on "ate" followed by a rise of 2.2. With straight legs lasting
*f* and *r*, the pitch stays at least one semitone below the requested opening level for
(0.2 / 1.2) × *f* + (0.2 / 2.2) × *r*. This is at most one sixth of the movement, wherever the turn falls.
The planned movements on takes 2 and 3 lasted 90.5 and 96.2 ms, giving upper bounds of 15.1 and 16.0 ms.
A full five-frame median needs three samples at that depth. With 10 ms spacing they span at least 20 ms.

This bound assumes exact tracking of the requested opening and linear pitch in performed time. With straight ramps,
both pitch methods used full windows at the measured minimum on both takes in the unshifted main alignment.
At most two samples were deep enough relative to the measured opening. On take 3 the opening window was also
centred 13 ms later than planned.

#### Earlier trials

`tools/perform.py` was given scores measured from two readings of "She ate the banana.", one stressing "she" and one
an incredulous question, and played them on a neutral recording. Each lost a turn: the rise before the fall on "she"
in the first, and the dip before the rise on "ate" in the second. The large final rise of the question passed.
Holding each turning point for three pitch frames recovered both turns on the neutral recording but caused misses on
others, so it was not adopted.

Placing each untimed turn halfway through its movement also recovered both turns on the neutral recording. Across the
two scores on all five carriers, five first-leg verdicts improved and one went from pass to undecided. On the neutral
carrier, the raw pitch tracks peaked 1.6–1.7 st above the requested opening level for the 2.1 st rise on "she". The
reliable tracks peaked 0.7–1.0 st above it, near or below the 1 st threshold for counting a turn. On take 3 with
midpoint placement, the main and wide alignments estimated the opening level at +10.2 and +7.7 st respectively.
Judge changes to the curve separately from the filtering and the choice of opening window.

### What timing can establish

P1 compares the output aligner's midpoint with the midpoint of the two mapped core edges. It also checks the
starts and ends of voiced stretches against the planned times. These checks can agree while the duration is
undecided. For example, on take 2 with the question's score both checks pass for "ate" but its duration could be
anywhere from 0.20 to 0.24 seconds against a target of 0.23 seconds.

The duration range assumes that each word contains its aligned core. A disputed alignment leaves duration
undecided. With agreement, the whole range must meet the tolerance for a pass, and the whole range must miss
for a failure. A duration plan that misses the target fails independently.

#### Why the earlier check gave misleading results

Both scores also missed timing targets in the original comparison. Some of these misses come from the measurement. Where there is no pause, the
aligner puts the boundary between two words at the middle of the gap between their cores. The performer stretches each
half of the gap by its own word's factor. For a gap of length *g* and factors *f* and *h*, the middle of the stretched
gap lies *g*(*h* − *f*)/4 later than the mapped boundary, so even perfect playback can fail the 30 ms check.

After "she" the gap was about 323 ms and the factors 1.69 and 0.71. This predicts a boundary about 79 ms early; it was
measured about 91 ms early. The last and first voiced frames around the gaps checked were all within 15 ms of their
expected times. This supports the retiming itself, but voicing cannot locate a word boundary inside a gap.

The midpoint calculation explains much less of the late boundary after “ate” in the question render. Mapping the
two core edges separately through the duration tier and taking their midpoint predicts a boundary 4 ms late. The
output aligner puts it 44 ms late because it places the end of the “ate” core 72 ms after its mapped position and the
start of the “the” core 8 ms after its mapped position. Correcting the midpoint calculation alone would still leave
a 40 ms discrepancy. The acoustic position of the word boundary remains unresolved.

Stretching gaps differently, or putting all the extra time into vowels, caused other misses.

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
