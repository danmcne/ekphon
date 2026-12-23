# First machine prototype: directed book reading with WordVoice (stage 4 of ROADMAP.md)

This proposal has yet to be implemented or tested.

## Aim
Test whether a few written directions help a synthesiser convey emphasis and phrasing across a chapter.
Compare a directed reading with the same synthesiser reading freely.

## What to build (v1)
One local command: chapter text + one voice reference clip -> one continuous WAV + an editable score
file beside the unchanged text.
- **Performer**: WordVoice (arXiv 2607.06461; CosyVoice3-based, 0.5B, Apache-2.0), free mode everywhere except
  marked words.
- **Score**: a JSON list of exceptions over numbered words, e.g. `[{"focus": 37}, {"break_after": 52, "size":
  "long"}]`; an empty list is valid. Bound to the exact source text and its word map; stale or ambiguous mappings are
  rejected. The director never reproduces the prose. Focus -> one calibrated gesture (WordVoice duration + pitch);
  break -> WordVoice boundary levels b0-b4.
- **Director**: a language model reads the context stage 1b justifies (default: the sentence alone) and proposes
  marks. The performer reads freely except where the score gives directions. Stage B tests whether the
  score can be limited to words the performer would get wrong. This requires WordVoice's free plan (the per-word attributes it predicts before speaking) to be
  readable, a reliable way to recognise focus in those attributes, synthesis that actually reuses the plan, and
  selective overrides that work. Disagreement with the plan alone proves no error, and a focus/break score cannot
  suppress a misplaced focus. Already-satisfied marks are omitted only where they can be identified reliably;
  otherwise the director gets a conservative instruction (mark only likely misreadings). If selective overrides
  fail, reconsider WordVoice.
- **Voice**: one authorised dry reference clip. That the clip carries pitch,
  anatomy and accent into the cloned output is a hypothesis; stage V screens only Body and Nose.
- **Check**: the word map (ordered source words, the intended occurrence of a repeated word, numbers expanded into
  several spoken words). When it is written: introduce a deliberate index shift, see the check fail, undo, rerun.

**Scope**. The first prototype marks only focus and break. Rise and fall would select WordVoice's
tone shapes, piano and forte its energy, added only if they audibly convey what is meant (energy may not sound like
vocal effort). Baseline pitch, register and accent are meant to come from the reference clip, not from the score
(a hypothesis; see Voice).

**Not in v1**: accent lexicon or IPA, pronunciation accidentals, language switching ("bad French"), several
characters' voices, training, voice conversion, SSML, a GUI, DSP effects.

## From Ekphon marks to WordVoice controls
WordVoice takes five controls for each word and chooses whatever is not set, so an empty slot sends nothing. The scales
come from the code that labelled its training data (`get_dsp.py` in the WordVoice-5A-Pipeline repository). To
translate an entry, draw its contour over the word and label that contour with the same rules.

| Ekphon | WordVoice | Rule |
|---|---|---|
| `^`, `_`, `^_`, `_^`, `^0` | tone: rise, fall, peak, valley, flat | a straight movement below 1.5 st over the word is flat; from 4.5 st it is "strong" |
| `+n`, `-n` | pitch, -1 to 1 | the word's mean height; 1 st is 0.065 |
| `:x` | duration in ms | x times the word's duration in the plain reading, in steps of 40 ms |
| dynamics | energy, 0 to 1 | 1 dB is 0.031 |
| `\|`, `\|\|`, `\|N` | boundary b0 to b4 | no gap, up to 50, 180 or 400 ms, longer |

**Declared choices** where the score leaves them free. Prominence has no control of its own: `**` raises the word 6 st
and 4 dB, `*` 3 st and 2 dB, and `*0` lowers it 2 st and 2 dB and makes it flat. The heights are those of
`tools/perform.py`.

**Lost:** the syllable chosen by `#n`, the time of a turn, and exact sizes. Report them with every rendering.

## Stages (each may stop the project)
Listening rule for every ear test: labels hidden, order randomised, loudness matched, context included; blind A/A
pairs first. Comparative tests ask "which would you keep listening to?", ties and "neither" allowed; a win is
repeated with the order reversed; unstable choices, or preferences as strong on A/A pairs, mean "can't tell".
Identification tests (V) allow "no difference" and "can't tell".

A. **Timing alone** - if a baseline recording is available. Lengthen silences at
   thought boundaries by a fixed rule; compare directly with the untouched audio and with a sham (the same total
   silence added at other plausible boundaries); the original against itself as A/A. If both edits win equally,
   try slower speech instead. Stop the project only if the rule also works when applied automatically across a
   whole chapter; then keep the pause rule.
1a. **Helsinki audit and timed pilot** (text only; CPU and a local language model; a few MB). Rebuild one chapter from
   LibriTTS file order and audit it against the source text (complete prose, paragraph and sentence boundaries); if
   reconstruction fails, use neighbouring utterances only and say so. Fix the label mapping on the dev set (label 2
   against the rest, for focus and for internal breaks). Time a handful of calls.
B. **Performer and hand marks** (GPU; WordVoice install, 5-15 GB, unverified until the manifest is read). Settles:
   whether it fits a small GPU in fp16, English intelligibility, whether unmarked words stay automatic in control
   mode, whether the free plan is readable. Four excerpts from a real chapter, marks chosen before hearing free
   output: free twice (A/A), hand focus+break, breaks only, the same number of misplaced marks; plus a line where free
   already has the right focus, marked again (does re-marking spoil it?). Also settles the free-plan
   hypotheses above (readable, focus recognisable, plan reused, selective overrides work). About 20 renders, zero
   language-model calls; calibration renders (up to 3, on a separate line) and extra controls budgeted separately.
   If breaks alone look promising, add misplaced breaks alone as their control.
   Direction work continues only if hand marks win repeatably over both free and misplaced marks on at least three
   of the four excerpts, without damaged diction. Stop: does not fit or reads English badly -> performer ruled out;
   marks inaudible -> revisit the performer; audible but not better -> stop score work. If free mode alone
   satisfies listeners, skip 1b and C; in D compare free with the original reader if supplied, otherwise judge free
   alone on sustained acceptability, fidelity and speed.
V. **Anatomy transfer** (optional, after B). One dry recording; neutral reference twice (A/A), Body alone, Nose
   alone, target pitch fixed (VOXWARP couples pitch and formants); first confirm the change is audible in the
   reference itself; four renders of one line. The question is identification, not preference: which change does
   the listener hear against neutral? If the listener cannot identify a change, report transfer as undetected (one
   line cannot show that cloning lost it); post-processing is a separate question.
1b. **How much must the director read** (only if B shows hand marks help). Arms: sentence alone, paragraph, chapter,
   a length-matched wrong context for each contextual arm, chapter repeated (A/A); the identical target inserted at
   a matched position. Intended marks are scored before any filtering against free mode, on held-out automatic
   labels. Score focus F1 and internal-break F1 separately, paired; exclude forced clip ends; resample whole books
   (sentences share context); by reader if few books survive. Declared before running: the margin, and how
   conflicting focus and break results decide. About 6 local calls per target; pilot timing from 1a sets N.
   Paragraph is adopted only if it beats the sentence alone and its placebo by the margin beyond repeat noise;
   chapter only if it beats both shorter contexts and its placebo; otherwise the shortest context, default the
   sentence alone. Wide intervals mean undecided. If chapter reconstruction failed in 1a, the paragraph and chapter
   arms become the audited neighbouring context and its matched placebo, and that arm is repeated as the A/A; it
   is adopted only if it beats the sentence alone and its placebo by the declared margin beyond repeat noise (about
   4 calls per target). These labels test predicting a narrator, not
   correcting the performer: the ear decides that in C.
C. **The director's marks by ear**: automatic against free, with the hand-marked reading kept as a reference (tells
   poor direction from poor execution); fresh excerpts; A/A pairs. If the free plan is unusable, test the
   conservative instruction here. Directed audio goes to D only after a repeatable preference over free here.
D. **A whole chapter**: an unseen chapter, directed (or free) against free (or the original reader, if supplied;
   without it, free alone is judged for sustained acceptability); identical chunk boundaries; up to 3 renders per
   chunk including an independent repeat; listened to on separate days, logging fatigue, skipped words and audible
   joins. Keep the reading only if faithful and fast enough, and either preferred in a comparison or satisfying
   throughout the chapter when heard alone; otherwise stop.

## Costs and resources
- Model calls in 1a, 1b, C and D. Allow one call per directed sentence in C and D. B needs none.
- Renders: B about 20 (+ up to 3 calibration, + extra controls), V 4, C about 20, D up to 3 per chunk.
- Check licences before downloading or using any resource. Keep cloned voices private.
- Downloads include Helsinki dev/test files (a few MB, CC BY 4.0); source texts
  for the audit (Gutenberg); WordVoice code, 0.5B checkpoint and dependencies (5-15 GB, unverified; its pinned
  environment includes training and serving extras that inference may not need).
