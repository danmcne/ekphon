# Ekphon, draft v0.7

Ekphon tells a reader how to speak a text. Put directions above the words and measurements or
interpretations below them. A line above the directions can say what the speaker means or feels.
The original words stay untouched. Each mark belongs to the word in the same position in the
sequence. A formatter can line them up for the eye.

```text
^ .     ^        |  .    **+2^4[25%]_5
> You   called,     I    came.
```

This excerpt leaves “You” and “I” free. Let “called” rise, make a break, then give “came” the main beat.
Start “came” two semitones above the key, rise four more to an early peak, then fall five from that peak.
The break has no fixed length. The two words with pitch marks use the same grammar.

**How much to write.** Choose the properties that matter for each word. These are alternatives for a single
slot. The author can stop at any row or specify timing without specifying height.

| Entry | What the reader must do | What is still free |
|---|---|---|
| `**` | Give this word the main prominence of its group | How to make it stand out |
| `**^_` | Also rise and fall | Starting pitch, both sizes and peak time |
| `**^4_` | Make the rise four semitones | Starting pitch, fall size and peak time |
| `**^4_5` | Fall five semitones from the peak | Starting pitch and peak time |
| `**+2^4_5` | Start two semitones above the key | Peak time |
| `**+2^4[25%]_5` | Reach the peak a quarter of the way through the movement | The path between the specified points |

Even the last entry leaves the word's duration free. An author can add `:1.25` to lengthen it by a quarter.
On a longer word, `#2` selects the second syllable. In `#2**+2^4[25%]_5:1.25` the level and the
lengthening apply to that syllable. The pitch movement still runs to the end of the word's reliable voicing.

**Status.** Draft 0.7 adds the intention line (section 8.1). Draft 0.6 added movements without numbers and an
optional time for a single turn. Sections 4 and 7 define their spelling and tests. The observation and playback
prototypes still use the 0.5 subset. Writing a target precisely does not guarantee that a voice can realise it or a
recording can resolve it.

## 1. Principles
1. **The text survives.** Text lines keep the source's words, their order and its line structure exactly (the full
   guarantee is in section 2, "What is kept exactly"); notation never mixes with them.
2. **Defaults, then deviations.** The header declares voice, key, accent, tempo and dynamic; scopes override them,
   including `\sempre` for marks on every word; a word's own marks win. An omitted property inherits from the
   enclosing scope; an omitted event with nothing to inherit is the performer's choice. Explicit neutral values
   (`*0`, `+0`, `^0`, `|0`) are instructions, not omissions.
3. **Relative units**: pitch in semitones from the key; loudness in dB from the voice's median; tempo as a scale on
   the declared rate; silence in milliseconds.
4. **One grammar at every level of detail.** A score can give emphasis alone, a melody in outline,
   numerical targets or a timed turn. Add detail where a distinction matters. No mode switch is needed.
5. **Minimality**: a new mark only when two readings people care about could not otherwise be told apart.
6. **Lexical in the rules, the rest in the marks.** Everything lexical (sounds, stress, lexical tone, pitch accent,
   sandhi) comes from the named pronunciation rules; marks describe focus, phrasing, intonation, dynamics, tempo and
   voice, and pitch marks are relative to the contour the rules predict for the unmarked reading. For English that
   contour is the key itself. (Other languages: design/other-languages.md.)

## 2. Layout
Each line of a score says what it is by its first characters:

| Start | Line |
|---|---|
| `> ` (or `>` alone for an empty source line) | **text**: one source line (or its first part) |
| `+ ` | **text continuation**: the next part of the same source line |
| `! ` (or `!` alone to end one) | **intention**: what the speaker means or feels, in free words |
| `^ ` | **direction**: what to perform |
| `_ ` | **observation**: what was measured |
| `" ` | **interpretation**: what it was taken to mean |
| `\` | command (header, part settings) |
| `%` | comment |
| empty | layout only; ignored |

Any other start is an error. Consume a line prefix once. On a text line remove only `>` and one ASCII
space. Everything after it is text, whatever characters it holds (`*`, `|`, `--`, `^`, `\`, `%`, digits, leading spaces). The visible prefix
survives editors that strip indentation.

**Fragments.** Lines group into fragments, each in this order: an optional intention, an optional direction line,
one text or continuation line, then an optional observation line and an optional interpretation line. A long source
line is wrapped into a text fragment followed by continuation fragments, each with its own notation rows and its
own slot count; the parts are joined with one space, and scopes and groups carry across the wrap. An intention or a
direction belongs to the text below it; observation and interpretation to the text above. An orphan intention,
notation or continuation line is an error. Each part (directions, observations, interpretations) keeps its own
scope stack across fragments; a fragment without a direction line inherits the directions in force; a scope still
open at the end of the score is an error.

**Words and slots.** The separators are the Unicode White_Space characters other than line breaks (space, tab,
no-break space ...); zero-width characters and combining marks belong to the word they sit in. The words of a text
line are its maximal runs of non-separators, punctuation included ("banana.", "COVID-19", "--", "|", "*note*" are
each one word), counted in logical (reading) order, also for right-to-left text. A continuation line continues the
word count of its text line. A notation line holds one **slot entry** per word, in order;
`.` is an empty slot. Commands, braces and boundaries in a notation line stand between slots and take no slot. The
**slot check**: each notation line has exactly as many slots as its text line has words; a mismatch is an error.
After an edit to the text, it points to the line whose notation no longer fits.

**Columns.** Runs of separators between words are not text: they only separate. A formatter may therefore pad text
and notation lines alike to put each slot over (or under) its word and give commands their own columns, and may
wrap a long source line into continuations at a word boundary. Columns carry no meaning; the parser counts. An
intention has no slots, so the slot check and the padding pass over it. In right-to-left text, a view renders each
word with its slot as one isolated cell.

**What is kept exactly**: the words (every character, zero-width and combining ones included), their order, the
line structure (source line breaks and empty lines), and the leading indentation of a source line (the separators
right after the prefix). **What is not**: separator runs between words and at line ends, which carry neither width
nor identity (a tab or a no-break space between words reads back as one space); a line of separators only reads
back as an empty line. The formatter never pads before a line's first word, since that would be indentation; when
commands precede the first slot, the first column may sit out of line. **Strip test**: reading the text lines back,
continuations joined with one space, gives the source with each interior separator run replaced by one space and
trailing separators removed. **Exact recovery** needs the source itself: `\source { file = "FILE" sha256 = "HEX"
final-newline = yes }` (final-newline defaults to yes). A tool verifies the digest and that the file's normalised
text equals the strip test's result before trusting the JSON's word offsets, and reports a missing or mismatched
source.

**Editing.** The slot check catches inserted and deleted words, not swaps or compensating edits. Editing tools
compare a changed text line with the last accepted version, move slots with their words, and ask when the alignment
is ambiguous (repeated words above all).

## 3. Header
Declare the version once per score. Use `\version "0.7"` for the grammar and tests in this draft.
Version 0.6 has no intention line. Version 0.5 also lacks movements without numbers and turn times.
A 0.7 reader accepts 0.6 and 0.5 scores and keeps their declared version. Apply the tests for that version.

**Compatibility.** A single arrow with a positive size in the 0.5 specification tests the net change.
In 0.6 it also constrains the shape. For example, a rise of five semitones followed by a fall of two meets the
0.5 endpoint target `^3` but fails the 0.6 single rise. The existing P1 prototype already checks shape.
Do not silently relabel old scores. When upgrading, flag single arrows for review if only the net
change is known.

A reader unable to interpret the declared version must say so before performing or converting the
score. A performer with partial support must identify any unsupported mark and its slot. A converter
must report losses, including a dropped turn time or a choice of size for an unnumbered leg.

The following header shows the available settings. File names and hashes in examples are placeholders.

```
\version "0.7"
\voice reader { sample = "takes/take1.wav" sha256 = "..." }
\key 190Hz  \range 12st
\accent en-US:espeak-ng-1.52
\lang en
\tempo 4.5sps  \mf
```

| Command | Meaning |
|---|---|
| `\version "0.7"` | notation version (required once) |
| `\voice NAME { sample = "FILE" sha256 = "HEX" recipe = "..." }` | a dry recording identifying the voice (sha256 required); optional recipe, e.g. `recipe = "voxwarp4 body=0.90 nose=0.40"`; omitted recipe parameters take the tool's defaults; an omitted recipe pitch follows the key; `\voice NAME` in a notation line switches voice for a passage |
| `\key 190Hz` / `\key g3` | pitch origin; default: median reliable F0 of the voice's sample |
| `\range 12st` | usual range (optional); default: the spread of reliable F0 in the sample |
| `\accent en-US:espeak-ng-1.52` | pronunciation rules by name and, after a colon, rule-set version (rule identifiers start with a letter; a colon followed by a digit is always lengthening) (open rule sets: eSpeak NG, CMUdict); `@VARIETY` and `\lang` without a version use the same family and version; `\via` names its own rule set; derived IPA is kept apart from explicit `/IPA/` overrides (versions here are illustrative) |
| `\lang en` | language of unmarked text |
| `\tempo 4.5sps`, `\mf`, `\quality modal` | defaults (a header dynamic stands alone; in notation lines dynamics attach to entries) |
| `\observation { source = "FILE" method = "..." }`, `\interpretation { listener = "..." }` | settings for the `_ ` and `" ` lines that follow |

## 4. Slot entries
An entry is `.` or a sequence of marks for one word. Write word-level marks first, then the syllable
choice, prominence, level, movement, lengthening, attached dynamics and annotation, in that order.
Omit any property the reader may choose or inherit. A dynamic can attach to `.` as in `.\p`.

| Mark | Example entry | Meaning |
|---|---|---|
| `.` | `.` | nothing for this word |
| `@VARIETY` | `@en-GB` | this word with another variety's rules (an accidental; the next word reverts) |
| `/IPA/` | `/ˈrɛdɪŋ/` | this word as transcribed; overrides all rules, including stress |
| `<spoken = slots>` | `<one hundred five = . *^3 .>` | the spoken form of the word, with one slot per spoken word; one entry whatever spaces it holds |
| `#n` | `#2**^4` | anchor on syllable n (from the active rules or the IPA) instead of the stressed one |
| `*`, `**`, `*0` | `*` | prominent; main prominence of its group (at most one per group; a group runs between boundaries or part ends); explicitly not prominent |
| `+n`, `-n`, `+0` | `+4` | level at the anchor vowel's onset (section 7), semitones from the key (or from a `\register`-shifted key) |
| `^`, `_`, `^0` | `^`, `_3`, `^_5` | rise, fall, or explicitly flat. A number specifies a leg size in semitones. |
| `[p%]` | `^4[25%]_5` | place the turn at p percent of the movement interval |
| `:x` | `:1.25` | lengthening of the word (of the chosen syllable with `#n`) against its unmarked duration at the current tempo |
| `"text"` | `"not the apple"` | annotation; one entry whatever spaces it holds; never tested; kept in JSON |
| `\p`, `\<`, `\>`, `\!` (attached) | `*\f`, `.\p\<` | dynamics and hairpins, attached to the end of an entry as in LilyPond, several in order, a dynamic before a ramp (section 6) |

Inside a notation line, `^` and `_` are movements, not prefixes: the prefix is only the first two characters of
the line. A word without lexical stress anchors on its first full vowel, else its first vowel. Marks apply to the
word's letters; punctuation in the word is ignored for anchoring. A word with no letters (such as "--" or "5%")
takes pitch and prominence marks only through a spoken form.

### 4.1 Pitch movements

Write the starting **level** with a sign, the **movement** with arrows. In plain text `^` points up and
`_` points down. A number after an arrow measures the distance travelled in semitones. Each leg starts
where the preceding leg ended. The pitch at the start comes from the level, if given, or from the performance.

| Movement | Reading |
|---|---|
| `^`, `_` | Rise, fall. The reader chooses the size. |
| `^_`, `_^` | Rise then fall, fall then rise. The reader chooses both sizes and the time of the turn. |
| `^4`, `_2.5` | Rise four semitones, fall two and a half semitones, respectively. |
| `^4_`, `^_5` | Specify only the rise or only the fall of a peak. |
| `_3^2` | Fall three, then rise two. Finish one semitone below the start. |
| `^[25%]_`, `_[75%]^` | An early peak, a late valley. Leave both sizes free. |
| `^4[25%]_5`, `_3[62.5%]^` | Time the turn and specify both sizes or just one. |
| `^0` | Keep pitch level throughout the interval, at whatever height the level or performer supplies. |

An empty slot `.` can inherit a movement (section 6). In the absence of inherited marks it leaves the
melody free. Under the same assumption, a bare `^` requires a rise. `+0` fixes the start at the key and
leaves the movement open. `^0` fixes the movement and leaves the start open. `+0^0` asks for both.
A rise and fall of equal size returns to its starting pitch but still has a peak.

**Grammar for the pitch part of a direction.** It follows prominence and precedes lengthening. Either
component may be absent. The empty pitch part alone cannot stand for an empty slot. In this grammar
braces mean repetition, square brackets mean optional material and quoted characters are literal.

```ebnf
pitch     = [ level ], [ movement ] ;
level     = ( "+" | "-" ), number ;
movement  = up, [ [ turn ], down ] | down, [ [ turn ], up ] ;
up        = "^", [ number ] ;
down      = "_", [ number ] ;
turn      = "[", number, "%]" ;
number    = digit, { digit }, [ ".", digit, { digit } ] ;
digit     = "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" ;
```

- Write the pitch part together, without spaces. Consume the line prefix first. In `^ ^ _` the first
  caret introduces the direction line and the two arrows occupy separate slots. In `^ ^_` there is one
  slot. A percent sign starts a comment only at the start of a line. Text and quoted annotations keep
  their literal characters.
- A specified leg size must be positive, except that a single upward arrow with numerical zero
  (`^0`, also `^0.0`) means flat. Write a fall with `_`, never a negative distance. Both legs of a turn
  must be nonzero and opposite. At most one turn fits a pitch part. In a spoken form each inner slot has its own pitch part
  and clock.
- A turn time belongs between the legs. Its value must be strictly between 0 and 100. Missing time
  leaves the turn free, with no implied midpoint. An omitted number remains unspecified even beside
  a numbered leg. Never supply zero to fill a blank.
- Reject an ill-formed entry as a whole. Report the line, slot and offending text. For example, `^^`
  repeats a direction, `^0_5` starts with a flat leg, `_0` is invalid, `^4[25%]` has no return,
  `[25%]^4_5` misplaces the time, and `^[100%]_` leaves no time for the fall. A reader must consume
  the entire entry, including any annotation or dynamic.

### 4.2 The clock for a turn

Use elapsed time in the **performed** word. Let A be the centre of the anchor vowel's opening pitch
window and B the last reliable voiced frame of that word (section 7). The target time of the peak or
valley is `A + (p / 100) × (B − A)`. Establish A and B after tempo, syllable and word duration changes.
Time before A, a final voiceless consonant and any following pause lie outside the interval. An internal
gap in voicing takes time on this clock. It supplies no pitch samples.

With A at 100 ms and B at 500 ms, `+2^4[25%]_5` asks for the following three points.

| Time | Pitch above the key | Role |
|---|---|---|
| 100 ms | +2 st | Start |
| 200 ms | +6 st | Peak |
| 500 ms | +1 st | End |

Changing `[25%]` to `[75%]` moves the peak to 400 ms and preserves all three heights. Doubling the
movement's duration doubles the delay from A to the peak. The score prescribes the points, their order
and the direction of each leg. The performer chooses the curvature and may linger at a height within
the timing test in section 7. A renderer that cannot voice the turn where requested must report the
limitation. Moving it to a convenient vowel changes the instruction.

## 5. Between slots

| Notation | Meaning |
|---|---|
| `\|` | group boundary: heard as a break with more to come; silence unspecified |
| `\|\|` | final boundary: heard as complete |
| `\|0`, `\|250`, `\|\|600` | the same with no pause, 250 ms, 600 ms of silence |

A boundary between two slots means a boundary between those two words; at the end of a notation line, after its
last word.

## 6. Scopes
Commands and braces in notation lines, LilyPond-style; dynamics and hairpins are the exception, attached to entries
(first two rows below). A command followed by `{ ... }` applies to the slots inside
the braces; without braces, until the next command of the same kind in the enclosing scope. Braces may open in one
notation line and close in a later one. Scopes nest; inner values win; leaving a scope restores the value in force
before it. Defaults merge property by property.

| Notation | Meaning |
|---|---|
| `\pp \p \mp \mf \f \ff` | dynamic, attached to a slot entry with no space, as LilyPond attaches it to a note (`.\p`): in force from that word until the next dynamic |
| `\<`, `\>` ... `\!` | crescendo, diminuendo, attached to the entry where the ramp starts (`.\<`) and ending on the entry that carries the next dynamic (`*\f`, reached on that word, then in force) or `\!` (an unspecified level); steady across the vowels in between |
| `\tempo 0.8`, `\tempo 4sps`; `\accel ... \atempo`, `\rit ... \atempo` | tempo scale or rate; speeding up, slowing down, back to the tempo in force before |
| `\register +4` | shifts the key by 4 semitones |
| `\range 0.6`, `\range 8st` | scales the pitch range (or sets it) within the scope: narrower for flat or compressed speech, wider for lively speech; explicit pitch marks inside are not scaled |
| `\quality breathy` | also `pressed`, `whisper`, `creak`, `modal` |
| `\sempre MARKS` | event marks applied to every slot in the scope unless the slot has its own: `\sempre *^2 { . . . }` |
| `\lang fr:espeak-ng-1.52`; `\lang fr \via en-US:naive-v0` | French, native rules; French through the reader's American sound inventory by a named rule set (rule sets still to be defined) |
| `\voice NAME` | another declared voice (a character) |

Command arguments are fixed by the command, so a number after `\tempo` is its argument, not a slot.

**Inheritance of melody.** The level and movement are separate properties. The entire movement is
one property, including both legs and any time. A local movement replaces the inherited movement in
full. A local prominence, level or lengthening leaves an inherited movement intact. For example,
under `\sempre *+2^4[25%]_5` the following slots resolve as shown.

| Written slot | Effective marks |
|---|---|
| `.` | `*+2^4[25%]_5` |
| `^_` | `*+2^_` |
| `^0` | `*+2^0` |
| `-1` | `*-1^4[25%]_5` |

A performer may choose the sizes of unnumbered legs to suit its voice, accent and range. Such choices
belong to that performance. They must not be written back as if the author had supplied them.

## 7. Tests
Tolerances are provisional until set in stage 2 from repeat measurements and audible differences. A direction is
met when the measured value has the right sign (for movements and offsets) and lies within tolerance; a change
smaller than the measurement resolution is flagged, not passed. The continuous zero targets `+0` and `^0` are
exempt from the sign and minimum-change rules: they pass when the measured value stays within tolerance of zero.
`|0` passes when no silence is detected (section 7's silence definition); `*0` is judged by the listener.
`±` is the standard uncertainty of the measurement (from repeats or the method's stated error); a result met or
missed only within that uncertainty is reported as undecided. Tests of a scope exclude inner scopes that override
the same property. Reliable F0 is the pitch track (10 ms frames) after, within each voiced stretch, octave errors
are repaired and a running median over ±20 ms is applied, its window narrowing symmetrically at the stretch's
edges; a voiced stretch shorter than 50 ms (the median's full window) is left out.

| Mark | Test |
|---|---|
| `*`, `**`, `*0` | listener: does the word stand out (`*`); is it the one that stands out most in its group (`**`); evidence: pitch excursion, duration, intensity against neighbours |
| `+n`, `-n` | 12 × log₂(F_start / key) in English, with F_start from the opening window in section 7.1. Tolerance 1 st. |
| `^`, `_`, combinations | ordered direction of each leg, with a size test only where numbered (section 7.1) |
| `^0` | every reliable point within 1.5 st of the opening level |
| `[p%]` | time of the peak or valley as a fraction of the movement interval (section 7.2) |
| `:x` | duration of the word, or of syllable n with `#n`, against the same unit in the performer's unmarked rendering at the same tempo (directions) or in the voice's neutral reading, scaled by tempo (observations) |
| `\|`, `\|\|` | listener: break with more to come / complete; evidence: final lengthening, pitch reset, pause |
| `\|N` | silence between the words (intensity below a threshold, stop closures excluded), N ms ±50 ms; `\|0`: no such silence |
| dynamics | vowel intensity against the voice's median vowel intensity, one fixed reference; provisional: pp -10, p -6, mp -3, mf 0, f +4, ff +8 dB; ramps: endpoint levels and a monotone trend across successive vowels |
| tempo | syllables per second in the scope, pauses excluded; ramps (`\accel`, `\rit`): a monotone trend in successive local rates |
| `\register` | median F0 in the scope against the key |
| `\range` (scoped) | spread (10th to 90th percentile, in semitones) of the observed pitch in the scope, words with explicit pitch marks left out, against the same passage read unmarked; an absolute range against the declared value; undecided when no voiced material remains or, for a relative range, when the unmarked spread is indistinguishable from zero |
| `\quality` | breathy: lower harmonics-to-noise ratio, higher H1-H2; pressed: lower H1-H2, flatter spectral tilt; whisper: no voicing; creak: irregular low F0 (thresholds to be set) |
| `@`, `/IPA/`, `\lang`, `\via`, `\accent` | realised phones against the phones the named rules predict |
| recipe | not recoverable from audio; proxies: median F0, formants and (for Nose) the spectrum on matched vowels at fixed pitch |

Each performer reports which marks and recipe parameters it does not play.

### 7.1 Checking a movement

Test shape, each written size and the time separately. Report each result. A definite failure of any
required property fails the movement. If none fails and any required result is undecided, the movement
is undecided. All required results must pass for a pass. An unwritten property requires no test.

**One opening window for level and movement.** If the anchor vowel starts the utterance or follows a
voiceless sound, take its voicing onset. Otherwise start at its aligned onset. From the first reliable
frame there or later in the vowel, take up to three consecutive 10 ms frames. Stop at a gap or the end
of the vowel, whichever comes first. Flag a window shorter than three frames. The opening frequency
F_start is the median of those frequencies. A is halfway between the first and last frame centres used.
For centres at 90, 100 and 110 ms, A is 100 ms. The frame at 120 ms is outside the window.

B is the centre of the last reliable voiced frame in the word. With no opening frame, the level and
movement are both undecided. With B at or before A, or fewer than two reliable frames from A through B,
the movement is undecided. A level can still be reported if its own evidence permits it.

**Measure in semitones.** For English, the change to a later frequency F is
`12 × log₂(F / F_start)`, with F_start the opening median. Use that median as the starting point even
when the score gives no level. For a language with a predicted pitch contour, first subtract the predicted
pitch from the observed pitch in semitones at each time. Use this difference contour throughout, including
the search for the turn (see `design/other-languages.md`).

**Identify the shape before comparing numbers.** The following provisional rule uses the prototype's
one-semitone reversal threshold. Starting at the opening level, follow the reliable samples in time order.
The first excursion reaching one semitone establishes the initial direction. Track its furthest value.
A retreat of at least one semitone confirms a turn there. Reverse the direction, track the new extreme
from the retreating sample and repeat. A smaller retreat alone leaves the direction unchanged.

- With no confirmed turn, test a single arrow by the signed change from A to B. Even a change smaller
  than one semitone can have a resolved sign. The reversal threshold determines the presence of a turn.
- With one confirmed turn, test the ordered directions and both signed changes through the peak or
  valley. A peak uses the maximum, a valley the minimum. The second change runs from that extreme to B.
  A resolved turn fails a single arrow, even if the endpoints alone go the requested way. More than one
  confirmed turn fails a one- or two-leg direction.
- For an unnumbered leg, any resolved change of the requested sign suffices. A resolved opposite sign
  or a demonstrably constant contour fails. If the evidence cannot distinguish the change from zero,
  report undecided. A missing, disputed or unmeasurable turn gives no individual leg measurements.
  A clearly observed straight contour fails a requested turn if both legs could have been resolved.
  When a gap or a choice of alignment prevents deciding between a straight path and a turn, report
  the shape undecided. Test the same shapes under all plausible alignments before accepting one.
- For a numbered leg also compare the measured signed change with the target within 1.5 st. The sign
  and resolution rules still apply. In particular a tiny leg cannot pass merely because its tolerance
  includes zero. A specified turn too small for the method to distinguish from a straight movement
  is undecided when this distinction decides the result.
- Test `^0` directly by the greatest absolute departure from the opening level over the interval. Every
  reliable point must lie within 1.5 st. A small resolved rise may meet both `^` and the tolerance for
  `^0`. These tests answer different questions about direction and allowable deviation.

### 7.2 Checking the turn time

Use the observed A and B in each measurement. For an observed turn at T, report
`100 × (T − A) / (B − A)`. Compare that percentage with the written percentage, **only when a time
was written**. Apply the same rule to a peak and a valley.

The provisional tolerance is **five percentage points** either side of the target, inclusive. This is
a draft convention for comparing implementations. Its perceptual significance remains untested.
Use the following rule to keep a coarse measurement from passing as precise timing.

1. Locate the extreme of the required shape without using the target time to select it. For a single
   extreme frame use its centre. For a contiguous plateau of equally extreme samples report its midpoint
   and retain its full span for testing. If disjoint stretches could contain the turn, or the turn can
   only be inferred across a gap in voicing, report timing undecided. Do not interpolate a peak in silence.
2. Allow at least half a frame step on either side of the extreme frame or plateau. Include any further
   uncertainty in the turn and the anchor times. Convert the resulting range to percentages in each
   admissible alignment. If the shape itself is disputed, leave timing undecided.
3. Pass if the full range of plausible times is inside the allowed band. Fail if it lies entirely
   outside on the same side. Otherwise report undecided. Do not average incompatible alignments into
   a passing time. Compare before rounding for display.

**Examples for checking an implementation.** Assume an adequately resolved trace, a 10 ms frame step,
fixed A and B as in section 4.2 and no additional uncertainty unless stated. The heights describe
landmarks on a reliable contour with smooth movement between them.

| Evidence | Target | Expected result |
|---|---|---|
| +2, +6, +1 st at 100, 200, 500 ms | `+2^4[25%]_5` | Pass. The peak spans 195–205 ms at frame resolution, inside 180–220 ms. |
| Same heights, peak at 400 ms | `^4[25%]_5` | Both legs pass, timing fails. |
| Same late peak | `^_`, `^4_`, `^_5` | Each passes. No time is requested. |
| −2, −6, −1 st at 100, 400, 500 ms | `_4[75%]^5` | Pass. The timed point is the minimum. |
| 0, +4, 0 st | `^_`, `^0`, `^` | The turn passes. Flat and a lone rise both fail. |
| Steady rise from 0 to +3 st | `^_2` | Fail. The fall is absent. |
| Peak plateau from 190 to 230 ms | `^[25%]_` | Timing undecided. The plateau extends past the allowed band. |
| Peak at 220 ms | `^[25%]_` | Timing undecided. The frame straddles the boundary. |
| No reliable voicing around the only possible peak | `^[25%]_` | Timing undecided. The gap still counts in elapsed time. |

## 8. What is asked above, what happened below

| | In sound | In meaning |
|---|---|---|
| **Above the text**: asked of the performer | `^ ` direction | `! ` intention |
| **Below the text**: found in a performance | `_ ` observation | `" ` interpretation |

### 8.1 Intention

An intention says in ordinary words what the speaker means, wants or feels: `! cannot believe it`,
`! correcting him: not the apple`, `! excited, out of breath`. A reader uses it to settle whatever the marks leave
free.

- **It stays in force** until the next intention, as *Allegro* does over a staff. `!` alone ends it.
- **It covers whole lines of the score.** To change it inside a sentence, wrap the text there with `+ ` and write the
  new intention above the new part. There is no need to repeat an unchanged intention above a wrapped part.
- **Everything after `! ` is free text.** It has no slots, marks or commands. Consecutive `!` lines are one
  intention, joined with one space.
- **The marks win.** Where a mark and the intention disagree, perform the mark. The intention never changes what the
  marks require, and no mark may be inferred from it and written back as if the author had supplied it.
- **It has no test in sound.** One feeling can be spoken in many ways, so no melody is prescribed for *excited* or
  *questioning*. The only test is a listener who has not seen the score: an interpretation line records what they
  heard, to be set beside the intention.
- **A performer that cannot use it says so**, as for any unsupported mark.

It is needed because the marks can be the same when the meaning is not: a sincere and a sarcastic *lovely* may share
their pitch, length and loudness as far as the marks go. An annotation in a slot (section 4) differs in that it is a
note to people. A performer may ignore it.

### 8.2 Observations and interpretations
```
\observation { source = "takes/take5.wav" method = "parselmouth 0.4.7, autocorrelation pitch 75-500 Hz" }
\interpretation { listener = "listener1" }
! cannot believe it
^ .     .     .     *^6
> She   ate   the   banana.
_ .     .     .     ^5.8±0.6
" .     .     .     "heard as disbelief"
```
Observation entries use the same marks with measured values and uncertainty; a pending observation is a line of
`.`. Numbers here are illustrative.

The movements without sizes and the turn times of section 4.1 apply to observation lines too. An unnumbered
observed leg records a known direction whose size is left unreported. Omit the percentage if timing is unknown. A
missing observation supplies no evidence for an instruction. In particular a measured net change accompanied by
“turn unresolved” cannot establish a straight movement or either leg of a turn.

In an observation only, a measured magnitude may carry its standard uncertainty immediately after the
number, as in `^4±0.3_5±0.4`. A timed observation can give `^4[25±3%]_5`. The time uncertainty is in
percentage points. These uncertainty values use the unsigned number grammar of section 4.1. They cannot
attach to an omitted value. Frame spacing, alignment sensitivity and the tolerance in section 7.2 do
not by themselves establish standard uncertainty. Record the measurement method and limitations with
the observation. When copying a measurement into a direction, choose what to require explicitly.

## 9. Derived forms
- **JSON**: lines, words with offsets into the stripped text (the strip test's result), slots, marks, scopes,
  parts, intentions with the words they cover, annotations, comments and separators; schema-versioned; score ->
  JSON -> score reproduces the score exactly. Preserve the distinction between an absent movement, a flat movement
  and an ordered sequence of directed legs. Each leg has its own optional size. A two-leg movement has an optional
  turn percentage. Keep omitted values absent through conversion. Preserve the written form separately from
  resolved defaults, including the spelling of numbers. Offsets into the original source are added, under their own
  name, only when a `\source` file has been verified.
- **Printed view**: the intention in italics on top, directions above the text (arrows with semitone numbers,
  dynamics as in music), observations and interpretations below. A view may display `^` and `_` as ↑ and ↓ and show
  the percentage at the turn. Only the ASCII spellings of the arrows are score syntax. A pitch staff relative to
  the key is optional.
- **Export**: SSML where it can express a mark (losses listed); WordVoice word-level controls.
- **Formatter**: pads columns so slots stand over their words; changes no meaning.

## 10. The five banana readings (first guesses; five independent excerpts sharing this header)
```
\version "0.7"
\voice reader { sample = "takes/take1.wav" sha256 = "..." }
\accent en-US:espeak-ng-1.52

! a plain report of what happened
^ .         .     .     *_2
> She       ate   the   banana.

! she did, not him
^ **^4:1.2  \sempre *0 {  .    .    _2 }
> She                     ate  the  banana.

! she did eat it, she did not throw it away
^ *0        **^3_3:1.25   .     *0
> She       ate           the   banana.

! it was the banana, not the apple
^ .         .     .     #2**^4_5:1.25
> She       ate   the   banana.

! cannot believe it
^ .         .     .     *^6
> She       ate   the   banana.
```
No tempo or dynamic is declared, so those are free, with levels and anything not written. The empty lines between
excerpts are layout only. Stage 2 adds an
observation line under each from the matching take.

## 11. Text full of notation characters
```
^ .      *_3   <five percent = *+3 .> |250  .   .    *0      .   .     <two = .>
> Rates  rose  5%                           --  see  *note*  |   page  2.
```
Nine words, nine slots: "5%" is spoken "five percent" with the prominence on "five"; a quarter-second pause before
the dash; the asterisks of "*note*" and the "|" are text and get ordinary slots; "2." is spoken "two". Nothing in
the text line is escaped or parsed.

## 12. Coverage example (v0.3's section 11 in the new layout)
*tomato* with British rules, prominence on its second syllable; a quarter-second pause; a crescendo from "not" to
forte on *croissant*, said in an American accent; then piano and slowing from "and", *très lentement* in native French
with a falling accent, the earlier tempo again, and mezzo-piano from "she".
```
\version "0.7"
\voice narrator { sample = "ref.wav" sha256 = "..." recipe = "voxwarp4 body=1.08 nose=0.3" }
\key c3 \accent en-US:espeak-ng-1.52 \tempo 4.5sps \mp
^ .  .     @en-GB#2*  |250  .\<  \lang fr \via en-US:naive-v0 { *\f }  ||
> I  said  tomato,          not                                  croissant.
^ \rit  .\p  .      \lang fr:espeak-ng-1.52 {  .     *_5       }  \atempo  .\mp  .
> and        then,                             très  lentement,            she   left.
```

## 13. Open points
Scripts without spaces (`\segment`, `= ` lines), tone and pitch-accent languages and right-to-left display: design
notes in design/other-languages.md, not part of v0.7.
The full grammar outside the pitch part of a slot remains to be formalised. The reversal and timing
tests need calibration, including the shortest interval on which listeners can distinguish an early turn
from a late one. Other open questions include silence detection and stop closures, thresholds for dynamics
and voice quality, transfer rules for `\via`, reusable named scopes and wrapping long entries.

Draft history. Claude and Codex prepared v0.5 on 2026-12-19. Version 0.6 adds optional precision
and turn timing on 2026-12-21. Version 0.7 adds the intention line on 2026-12-23.
