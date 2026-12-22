# Beyond English: design notes for other scripts and languages (Claude, 2026-12-19; not implemented)

The current draft covers English. How would a score work with right-to-left scripts, text without
spaces between words, or languages where pitch distinguishes words?

## 1. The principle that carries over: lexical in the rules, the rest in the marks
Everything lexical belongs to the pronunciation rules named by `\accent` (and `\lang`): sounds, where stress falls,
lexical tone, pitch accent, lexical phonation. That is the key signature. The rules predict the reference contour
from the whole utterance with its phrasing, not word by word from a dictionary: Mandarin tone sandhi and the neutral
tone, Yoruba downstep and downdrift, the realisation of Tokyo Japanese and Swedish accents all depend on context.
The marks describe what is not lexical: focus, phrasing, intonation, dynamics, tempo, voice. Pitch marks, levels and
movements alike, are measured **on the difference in semitones between the observed contour and the contour the
rules predict for the unmarked reading**, turning points included:
- in a stress language (English, Arabic, Italian) the rules predict no lexical pitch, so the reference is the
  constant key and the difference is the observed contour itself: v0.5's definitions apply as written;
- in a tone language (Mandarin, Cantonese, Vietnamese, Thai, Yoruba) the reference is the lexical tone contour, so
  `+2` raises a syllable's tone by 2 semitones; `^0` means the tone keeps its predicted shape (a correctly executed
  falling tone passes; `^0` says nothing about height, which is the level's business); and `^3` on a final syllable
  asks for a boundary rise there. Whether a boundary movement is added on top of the final tone or replaces it (as
  reported for some Cantonese question rises) is part of that language's rules; an observation says which it found,
  or "undecided" where pitch alone cannot tell;
- in a pitch-accent language (Tokyo Japanese, Swedish, Serbo-Croatian) the reference is the lexical accent pattern.
Accidentals stay accidentals: a word with another tone or accent is overridden by `/IPA/`, where IPA already has the
notation (Chao's tone letters ˥ ˦ ˧ ˨ ˩, themselves a five-level relative staff, 1930; the downstep mark ꜜ), or by
`@VARIETY` (a Kansai word in a Tokyo reading, like a British word in an American one).
Tests in tone languages therefore need a model of the speaker's tones in context (estimated from the voice's
neutral reading) before a deviation can be measured. Where lexical phonation obscures F0 (Vietnamese glottalised
tones), a measurement may be undecided rather than wrong.

## 2. What intonation does in tone languages, and what the notation needs for it
In Mandarin, focus widens the pitch range of the focused syllable, and lengthens it and makes it louder; what
follows is compressed in pitch range (post-focus compression), while studies differ on duration (Chen, Wang and Xu
2009 found virtually no post-focus shortening) and find regional differences; what precedes stays roughly neutral.
The PENTA model treats tone, focus and sentence type as parallel layers acting on F0. Questions and
attitudes use final particles (in the text already) and boundary tones superimposed on the final syllable. So the
notation needs: prominence `*` (the performer realises it as range expansion and lengthening), boundary movements on
the final unit (section 1), and **pitch range as a scope**: `\range 0.6 { ... }`, now in SPEC.md section 6. It
serves English too (lively against flat delivery). Its test compares the spread of the observed pitch (the 10th to
90th percentile, in semitones) with the same passage read unmarked, leaving out words with explicit pitch marks; the
ratio is the scale. (The spread of the difference contour would be wrong: an unmarked reading that matches its
tones has none, so compressing the tones would increase it.) An absolute range (`\range 8st`) needs no baseline.
Explicit pitch marks inside the scope are not scaled: a word's own marks win.

## 3. Scripts without spaces (Chinese, Japanese, Thai, Lao, Khmer, Burmese)
v0.5 counts words as runs between separators, which makes a Chinese line one word. Two additions, both in the
pattern "named rules, then explicit overrides":
- Scripts that write spaces between syllables (Vietnamese) need nothing new: each space-separated unit is a
  syllable.
- `\segment zh-CN:RULES` names a versioned segmenter (Unicode UAX #29 with dictionaries, as in ICU; MeCab with
  UniDic for Japanese; one unit per character for Chinese, where a character is usually a syllable). Text lines stay
  verbatim (`> `) and authoritative; slots follow the segmenter's units.
- Where the segmenter is wrong or absent, a **segmentation row**, prefix `= `, gives the units explicitly as their
  lengths in grapheme clusters (`= 1 2 2 1` for 她 / 吃了 / 香蕉 / 。). It holds numbers only, so nothing in it can
  collide with the text, and real spaces in the source (an English name inside Chinese text) stay where they are.
- For these scripts the text line is not padded or wrapped in the file; alignment and wrapping are done in a view.
The anchor unit for `#n` and for marks inside a word is set by the language's rules: the syllable by default, the
mora for Japanese.

Example (one reading; Mandarin for "SHE ate the banana", focus on 她 with the rest compressed; one unit per
character, so no segmentation row is needed):
```
\lang zh-CN  \accent zh-CN:rules-v0  \segment zh-CN:grapheme
^ *:1.3 \range 0.6 { . . . . } .
> 她吃了香蕉。
```
Six units, six slots, matched by order; a view shows each character with its entry. The tones (four high level, a
neutral tone on 了) come from the rules and are not written; `*` asks for the focus expansion, `\range 0.6` for
post-focus compression.

## 4. Japanese in particular
Mixed kanji and kana without spaces: units from a dictionary segmenter (or a `= ` line); readings of kanji through
the existing spoken form, which here plays the part of furigana (`<にほん = ...>`). Inside a Japanese spoken form the
units are morae, counted consistently: a small ゃ, ゅ or ょ joins the kana before it (きょ is one mora), while ん, っ
and the long-vowel mark ー are morae of their own; ん and ー carry pitch on the nasal or the lengthened vowel; っ (a
closure, or sustained frication before s and sh, sometimes partly voiced) has no reliable pitch anchor, and the rules
say how a mark on it is resolved;
lexical pitch accent from the dictionary rules, the accent kernel and downstep overridable by IPA; phrase-level
intonation (initial rise, boundary tones on the final mora, focus raising and later compression) through the
ordinary marks relative to the lexical pattern. (Whether Japanese compresses after focus as Mandarin does is
disputed in the literature, so the rules should not assume it.) Prior art for the analysis: J_ToBI and X-JToBI. Vertical writing is
a matter of display: the file is in logical order.

## 5. Right-to-left scripts (Arabic, Hebrew, Persian, Urdu)
- Order: v0.5 already counts words in logical (reading) order, so the file is correct whatever the display.
- Display: in a plain editor, a right-to-left text line is shown right to left but the ASCII notation line above it
  left to right, so the columns face opposite ways, and logical order alone cannot keep them aligned. A view
  therefore first resolves the whole text line with the Unicode bidirectional algorithm (UAX #9), so that an English
  phrase inside Arabic keeps its own order, and then places each word's entry (left to right inside it) over the
  word where the algorithm put it; the stored file stays in logical order. This is a tooling task, not a notation
  change.
- Arabic is a stress language, so the marks apply as in English. But ordinary Arabic script omits short vowels, and
  the anchor vowel cannot be found without them: the rules must vocalise (a diacritiser), and ambiguous words
  (كتب: kataba, kutiba, kutub) are fixed by a spoken form written vocalised (`<كَتَبَ = *>`) or by IPA. Varieties
  (Modern Standard, Egyptian, Levantine) are accents, with accidentals as in English. Digits and Latin words inside
  Arabic text are handled by logical order.
- Vocalised teaching texts in Standard Arabic would make a natural first right-to-left test.

## 6. What an adapter brings
A segmenter (if the script has no spaces), pronunciation rules that predict the lexical prosody in context, the
anchor unit, a model of the speaker's tones or accents for the tests, and listeners who speak the language. The
notation itself should need only the scoped `\range` (already in SPEC.md) and section 3's `\segment` and
segmentation row.

## 7. Prior art for adapters
Language-specific ToBI systems (J_ToBI and X-JToBI for Japanese; Mandarin and Pan-Mandarin ToBI, adapted because
tone and intonation interact), the International Prosodic Alphabet proposal (IPrA) for cross-linguistic labels,
Chao's tone letters, Xu's PENTA model and post-focus compression studies, Unicode UAX #29 and ICU dictionary
segmentation.
