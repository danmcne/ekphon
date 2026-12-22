# Prior art and facts gathered while planning (2026-12-19)

Collected by Claude from web searches and published sources; the verification level is stated per item.

## Notations (Claude's web searches; verification stated)
- **GAT 2** (Selting et al., Gesprächsforschung 10, 2009; English version 2011): German conversation-analysis
  transcription with prosody at three detail levels (minimal, basic, fine). Confirmed in search snippets: loudness
  `<<p>>`, `<<pp>>` with marked scope; tempo `<<len>>`; high register `<<h>>`; pauses `(.)`, `(-)`, `(1.5)`;
  breathing; phrase-final pitch movements by punctuation. From Claude's memory only, unconfirmed: `<<f>>`, `<<ff>>`,
  `<<all>>`, `<<cresc>>`, `<<dim>>`, `<<acc>>`, `<<rall>>` (musical terms for loudness and tempo).
- **PoLaR** (Ahn, Veilleux, Shattuck-Hufnagel; ICPhS 2019; polarlabels.com): tiers Prosodic Structure, Points (F0
  turning points), Ranges (local pitch range) and Levels (each point scored 1-5 by quintile within the range);
  "maximally transparent", phonetic not phonological, used alongside other systems.
- **Chow and Brown 2018** (Frontiers in Psychology; PMC5844974): musical notation for speech melody, the pitch of
  every syllable, building on Steele 1775; notes that no dominant phonetic or phonological model uses musical
  elements.
- **Prosogram** (Mertens): automatic stylisation of speech melody and rhythm into level and contour tones per
  syllable (a transcriber, not a theory).
- **RaP** (Rhythm and Pitch; Dilley and Breen): alternative to ToBI, comparable reliability for prominence and
  boundaries.
- **IPrA** (International Prosodic Alphabet): a search summary says it was proposed in response to ToBI's
  shortcomings; Claude recalls Hualde and Prieto 2016, Laboratory Phonology (unconfirmed).
- Already in the section below: SSML 1.1, ToBI, INTSINT, Steele 1775, WordVoice's five word-level attributes, Unisyn
  (accent "key signature"), IPA.
- None found, in these searches, that combines a declared voice/key/accent header, relative pitch levels and
  movements, dynamics and tempo, accent accidentals and language switches, and that is both transcribable from
  audio and performable by a synthesiser.


## Synthesis, direction and data (Claude's searches; verification level stated)
- **WordVoice** (Nie et al., arXiv 2607.06461, 2026-07-07). Read: arXiv abstract, demo page, GitHub README (via raw
  files). Built on CosyVoice3; checkpoint WordVoice-base-0.5B; zero-shot cloning from a reference clip; Mandarin and
  English. Per-word controls: duration; boundary, 5 levels b0-b4; energy 0-1; pitch -1..1 (word-core F0);
  tone, 7 shapes (flat, rise, strong rise, fall, strong fall, peak, valley). **Free mode** (the model plans prosody)
  and **control mode** (override chosen words). A released pipeline (MFA-based) extracts the same five attributes
  from recorded audio. Code and weights Apache-2.0; dataset under its own licence. Not known: English quality,
  memory requirements and handling of long-form context.
- **LLM-directed audiobooks** (abstracts via search only): Deep Dubbing (arXiv 2509.15845: LLM writes per-character
  timbre descriptions and per-line emotion instructions for an instruct-TTS); MultiActor-Audiobook (arXiv 2505.13082,
  Interspeech: character personas + per-line instructions, sentence given with surrounding context); Dopamine
  Audiobook (arXiv 2504.11002, training-free multimodal-LLM agent). All direct in words, not in a measurable score.
- **LibriQuote** (arXiv 2509.04072): ~5.3k hours of character quotations from LibriVox with context; its authors
  report open TTS less expressive and natural than the human quotations.
- **Helsinki Prosody Corpus** (Talman et al. 2019, arXiv 1908.02262; github Helsinki-NLP/prosody): word prominence
  labels for LibriTTS clean (262.5 h, 1,230 speakers), automatic (wavelet method of Suni et al. 2017); text-only
  prediction benchmark, sentence level, BERT best. Claude's search found no study of paragraph- or chapter-level
  context for this task (absence in one search, not proof).
- **Crowdsourced emphasis on LibriTTS** (arXiv 2310.08464): one eighth of train-clean-100 annotated; frames prominence
  as given/new/contrastive.
- **Seed-VC** (arXiv 2411.09943): zero-shot voice conversion from a 1-30 s reference; option f0-condition keeps the
  source pitch contour (used for singing). Memory per variant unclear.
- **Unisyn** (Fitt & Isard, CSTR Edinburgh): one accent-independent master lexicon (keysymbols built on Wells's
  keywords) + ordered rules give accent-specific lexica down to region/town/speaker; IPA output; non-commercial
  licence. Matches "key signature + accidentals" for accent.
- **SSML 1.1** (W3C 2010): voice, lang switch, per-word IPA (phoneme), lexicons, prosody pitch in Hz or semitones,
  contour targets, volume x-soft..x-loud, rate.
- Joshua Steele, 1775 (*Prosodia Rationalis*, 1779): speech pitch traced on a musical staff; symbols for accent,
  emphasis, quantity, pause, force.
- Not confirmed: a list entry says "SoproTTS" (135M, English, cloning, emotion control); a search summary claimed it
  has per-word pitch/energy controls, but the list entry does not say so (likely confused with WordVoice).


## VOXWARP voice transformation controls
A single-file browser app ("VOXWARP - voice transformer"), a phase vocoder with source/filter split. Banks: Voice
(Target pitch 50-400 Hz; Body = whole tract scale 0.6-1.5, formants tied to pitch by VTL_K = 0.32 so Body is the
departure from the head size that fits the pitch; Throat = pharynx vs mouth, lowers F1/F2 only; Speed), Timbre
(Breath, aspiration into the source, whisper past 85%; Press, harmonic contrast/effort; Nose, velar pole ~280 Hz +
antiformant ~1 kHz), Choir (voices, stack, spread), Character (growl, drive, crush, tone), Space (room, reverb).
Presets save as JSON; renders download as WAV.
