#!/usr/bin/env python3
"""Measure recorded readings and write them as Ekphon observation lines (SPEC.md sections 7 and 8).

Usage:
  observe.py TEXT KEY_WAV [WAV ...]     KEY_WAV is the neutral reading: it sets the key and the reference durations
  observe.py --selftest

For each recording: cut to the speech; find the words by forced alignment (wav2vec 2.0, letters; word edges at the
midpoints between word cores, or at the ends of a pause), and their phones by warping a synthetic reading of each word
(Praat's eSpeak voice) onto it by dynamic time warping; find each word's anchor vowel (the stressed one from espeak-ng; without a stress mark the first full
vowel, else the first vowel), and measure per word
  level        median reliable F0 over the anchor vowel's first 30 ms of voicing, in semitones from the key  (+n)
  movement     from the middle of that window to the word's last reliable voiced frame, relative to the level.
               A turn requires a reversal of at least 1 semitone. At most one turn can be written   (^n, _n, ^r_f, _f^r)
  lengthening  word duration against the same word in KEY_WAV, scaled by the overall tempo   (:x)
Pitch is reliable F0 (SPEC.md section 7): within each voiced stretch, octave errors repaired, then a running median
over ±20 ms whose window narrows symmetrically at the stretch's edges; stretches shorter than 50 ms are left out.
Pitch values and their sensitivities use the main alignment only: the mean and half range over two pitch methods
(autocorrelation and cross-correlation) at three shifts (0 and ±15 ms). This spread is not a standard uncertainty
(± in SPEC.md). Durations have no sensitivity because shifting both boundaries alike cannot estimate it.
The other alignments test which marks survive. They can duplicate the main alignment, so they get no weight in
its averages. When a turn is disputed, keep the main net change only if every alignment measures it, all complete
estimates move at least FLAT the same way and none show complex or opposed turns. Annotate "turn unresolved".
Otherwise omit the disputed movement and annotate "movement unresolved". An unmeasurable value is left out.
Prominence is a listener judgement.
Praat's eSpeak synthesis is not exactly repeatable, so the synthetic reading of each text is made once and cached in
~/.cache/ekphon/, which makes repeated runs give identical results.
"""
import hashlib
import math
import os
import re
import subprocess
import sys
import unicodedata

import numpy as np
import parselmouth
import torch
import torchaudio
from parselmouth.praat import call

FLOOR, CEILING = 60, 300            # Hz, for a male voice
VOWELS = set("iyɨʉɯuɪʏʊeøɘɵɤoəɛœɜɞʌɔæɐaɶɑɒɚɝᵻ")
REDUCED = set("əɐɚᵻ")              # not full vowels, for the anchor of an unstressed word
VOICELESS = set("ptkfθsʃhxçʔ")      # a word ending in one of these ends with its consonant, not with voicing
TURN = 1.0                          # semitones each way before a contour counts as rise-fall or fall-rise
DISAGREE = 2.0                      # semitones: estimates whose overshoots differ more disagree on shape
FLAT = 1.5                          # semitones: SPEC.md section 7 tolerance of ^0 (every point within it of the onset)
BLIP = 2                            # frames (20 ms): shorter excursions are not reliable F0 (SPEC.md section 7)
STEP = 0.01                         # seconds per pitch frame
EPS = 1e-9                          # seconds: a frame on an interval's edge is inside, whatever the float rounding
ST_EPS = 1e-9                       # semitones: a change of exactly TURN counts, whatever the float rounding
SHIFTS = (-0.015, 0.0, 0.015)       # seconds: alignment shifts for the sensitivity
WINDOW = 0.03                       # seconds: a level is the median of the anchor vowel's first 30 ms of voicing
ALIGN_DUR, ALIGN_DUR_S = 0.10, 0.015   # lengthenings that alignments put further apart than the larger of these
                                       # (relative; seconds) are not written: P1's duration tolerance
CACHE = os.path.expanduser("~/.cache/ekphon")
PAUSE_DB = 25.0                     # dB below the recording's 95th-percentile intensity: silent (provisional)
PAUSE_S = 0.15                      # seconds: a silent run this long between words is a pause, not a closure
AMBIGUOUS = (0.10, 0.20)            # seconds: silent runs of these lengths are decided both ways in the screen
VARIANTS = {"main": (0.6, 0.4, False),       # (cut lead, cut tail, flip ambiguous pauses) of each alignment
            "wide": (0.8, 0.6, False),
            "pauses": (0.6, 0.4, True)}
_REFERENCES, _ALIGNER = {}, {}


def espeak_version():
    out = subprocess.run(["espeak-ng", "--version"], capture_output=True, text=True, check=True).stdout
    return re.search(r"(\d+\.\d+(?:\.\d+)?)", out).group(1)


METHOD = ("observe.py: Praat {} via parselmouth {}; ac and cc pitch {}-{} Hz; words by forced alignment (torchaudio {} "
          "wav2vec 2.0 base 960 h), edges at core midpoints or pause ends, phones by DTW of Praat's eSpeak words, "
          "also shifted 15 ms each way; stress from espeak-ng; main alignment mean of up to six estimates").format(
              parselmouth.PRAAT_VERSION, parselmouth.__version__, FLOOR, CEILING, torchaudio.__version__)


def st(f, ref):
    return 12 * math.log2(f / ref)


def pitches(snd):
    """Two raw pitch analyses: autocorrelation and cross-correlation."""
    kw = dict(time_step=STEP, pitch_floor=FLOOR, pitch_ceiling=CEILING)
    return snd.to_pitch_ac(**kw), snd.to_pitch_cc(**kw)


def voiced(pitch):
    f = pitch.selected_array["frequency"]
    return pitch.xs()[f > 0], f[f > 0]


def fold_octaves(fs, window=5, limit=9.0, passes=10):
    """Octave errors repaired locally: a frame more than LIMIT semitones from the median of its neighbours (up to
    WINDOW voiced frames each side) is moved by an octave towards them, repeated until nothing changes, so frames
    repaired in one pass help judge the next. Local, so a burst of noise before the voice cannot shift everything
    after it, as Praat's global "Kill octave jumps" did on a take. None when the passes do not settle (a stretch
    half in one octave and half in the other flips back and forth): which half is right cannot be told."""
    cur = fs.astype(float).copy()
    for _ in range(passes):
        out = cur.copy()
        for i in range(len(cur)):
            neighbours = np.concatenate([cur[max(0, i - window):i], cur[i + 1:i + 1 + window]])
            if len(neighbours) == 0:
                continue
            d = 12 * math.log2(cur[i] / float(np.median(neighbours)))
            if d > limit:
                out[i] = cur[i] / 2
            elif d < -limit:
                out[i] = cur[i] * 2
        if np.array_equal(out, cur):
            return cur
        cur = out
    return None


def despike(fs, half=BLIP):
    """Running median over up to HALF frames each side of one voiced stretch, the window narrowing symmetrically
    at its edges: away from the edges it removes excursions of HALF frames or fewer whatever their size; it keeps
    ramps, steps and plateaus, and reads the same backwards."""
    out = fs.astype(float).copy()
    for n in range(len(fs)):
        w = min(half, n, len(fs) - 1 - n)
        out[n] = np.median(fs[n - w:n + w + 1])
    return out


def reliable(ts, fs):
    """Reliable F0 (SPEC.md section 7): within each voiced stretch (split at gaps between frames), octave errors
    repaired, then the running median; a stretch shorter than the median's full window has nothing to be judged
    against and is left out, as is one whose octave cannot be settled."""
    out, keep = fs.astype(float).copy(), np.zeros(len(ts), bool)
    for seg in np.split(np.arange(len(ts)), np.flatnonzero(np.diff(ts) > 1.5 * STEP) + 1):
        folded = fold_octaves(fs[seg]) if len(seg) >= 2 * BLIP + 1 else None
        if folded is not None:
            out[seg] = despike(folded)
            keep[seg] = True
    return ts[keep], out[keep]


def tracks(snd):
    """Reliable F0 for both pitch methods."""
    return [reliable(ts, fs) for ts, fs in map(voiced, pitches(snd))]


def speech_part(snd, lead=0.6, tail=0.4):
    """The recording cut to its speech: from LEAD seconds before the first voiced frame to TAIL after the last (wide
    enough for a long initial "sh" and a breathy final vowel, which carry no pitch)."""
    t, _ = voiced(pitches(snd)[0])
    if len(t) == 0:
        raise ValueError("no voiced speech found")
    start, end = max(snd.xmin, t[0] - lead), min(snd.xmax, t[-1] + tail)
    return call(snd, "Extract part", start, end, "rectangular", 1.0, "yes")


def nuclei(ipa):
    """Vowel nuclei of an espeak-ng IPA word, in order, as (first vowel character, carries primary stress)."""
    out, prev_vowel, pending = [], False, False
    for ch in ipa.replace("ː", ""):
        if ch in "ˈˌ":                 # a stress mark starts a syllable, even between two vowels
            pending = pending or ch == "ˈ"
            prev_vowel = False
            continue
        is_vowel = ch in VOWELS
        if is_vowel and not prev_vowel:
            out.append((ch, pending))
            pending = False
        prev_vowel = is_vowel
    return out


def anchor_index(ipa):
    """The anchor nucleus (SPEC.md section 4): the stressed one; without stress the first full vowel, else the first."""
    ns = nuclei(ipa)
    for i, (_, stressed) in enumerate(ns):
        if stressed:
            return i
    for i, (v, _) in enumerate(ns):
        if v not in REDUCED:
            return i
    return 0


def anchor_vowel(vowels, ipa, word):
    """The aligned vowel interval that anchors the word, or None when the word has no letters (SPEC.md section 4:
    such a word takes pitch marks only through a spoken form) or the aligned vowels and the rules' nuclei cannot be
    matched one to one."""
    if not any(c.isalpha() for c in word) or not vowels or len(vowels) != len(nuclei(ipa)):
        return None
    return vowels[anchor_index(ipa)]


def espeak_words(text, voice="en-us"):
    out = subprocess.run(["espeak-ng", "-q", "--ipa", "-v", voice, "--stdin"], input=text, capture_output=True,
                         text=True, check=True)          # on stdin, so text starting with "-" is never an option
    return out.stdout.split()


def synthesize(text):
    syn = call("Create SpeechSynthesizer", "English (America)", "Male1")
    out = call(syn, "To Sound", text, "yes")
    return ([o for o in out if isinstance(o, parselmouth.Sound)][0],
            [o for o in out if isinstance(o, parselmouth.TextGrid)][0])


def reference(text):
    """The synthetic reading of TEXT, made once and cached (in memory and in ~/.cache/ekphon/)."""
    if text in _REFERENCES:
        return _REFERENCES[text]
    stem = os.path.join(CACHE, hashlib.sha256(("Male1|" + text).encode()).hexdigest()[:16])
    if not (os.path.exists(stem + ".wav") and os.path.exists(stem + ".TextGrid")):
        snd, tg = synthesize(text)
        os.makedirs(CACHE, exist_ok=True)
        snd.save(stem + ".wav", parselmouth.SoundFileFormat.WAV)
        call(tg, "Save as text file", stem + ".TextGrid")
    ref = (parselmouth.read(stem + ".wav"), parselmouth.read(stem + ".TextGrid"))   # always the saved version
    _REFERENCES[text] = ref
    return ref


def alignment_words(text):
    """Keep one spelling per slot. The English aligner has A-Z and the apostrophe, and no spoken forms."""
    words = []
    for label in text.split():
        word = "".join(c for c in label if c == "'" or not unicodedata.category(c).startswith("P"))
        if not re.fullmatch("[a-zA-Z']+", word) or not word.strip("'"):
            raise ValueError(f"cannot align {label!r}: use English words spelled with A-Z and optional apostrophes. "
                             "Spoken forms and other alphabets are not supported yet.")
        words.append(word.upper())
    if not words:
        raise ValueError("cannot align empty text: supply the words in the recording")
    return words


def ctc_cores(rec, text):
    """Each word's core (label, first letter's start, last letter's end) from a forced alignment of the text's
    letters by the wav2vec 2.0 base model fine-tuned on 960 h of LibriSpeech (torchaudio; MIT). CTC marks only
    where each letter is emitted, so cores sit inside the words."""
    words = alignment_words(text)
    if "model" not in _ALIGNER:
        bundle = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
        _ALIGNER.update(model=bundle.get_model().eval(), rate=bundle.sample_rate,
                        index={c: i for i, c in enumerate(bundle.get_labels())})
    rate, index = _ALIGNER["rate"], _ALIGNER["index"]
    wav = torch.tensor(call(rec, "Resample", rate, 50).values[0], dtype=torch.float32)[None]
    with torch.inference_mode():
        emission = torch.log_softmax(_ALIGNER["model"](wav)[0], dim=-1)
    tokens = torch.tensor([[index[c] for c in "|".join(words)]], dtype=torch.int32)
    path, scores = torchaudio.functional.forced_align(emission, tokens, blank=0)
    spans = torchaudio.functional.merge_tokens(path[0], scores[0].exp())
    frame = wav.shape[1] / emission.shape[1] / rate
    out, k = [], 0
    for label, w in zip(text.split(), words):
        sp = spans[k:k + len(w)]
        out.append((label, rec.xmin + sp[0].start * frame, rec.xmin + sp[-1].end * frame))
        k += len(w) + 1                             # the letters and the "|" after them
    return out


def sounding(rec):
    """(frame times, sounding?, voiced?, silent runs): a frame sounds when its intensity is within PAUSE_DB of the
    recording's 95th percentile or it is reliably voiced; silent runs are (start, end) of the other frames."""
    inten = rec.to_intensity(minimum_pitch=FLOOR, time_step=STEP)
    t, v = inten.xs(), inten.values[0]
    loud = v >= np.percentile(v, 95) - PAUSE_DB
    before = np.arange(t[0] - STEP, rec.xmin, -STEP)[::-1]      # the analysis window leaves the edges without
    after = np.arange(t[-1] + STEP, rec.xmax, STEP)             # frames: they take the nearest frame's state
    t = np.concatenate([before, t, after])
    loud = np.concatenate([np.full(len(before), loud[0]), loud, np.full(len(after), loud[-1])])
    vt = tracks(rec)[0][0]
    voiced_ = np.array([len(vt) > 0 and np.min(np.abs(vt - x)) < STEP / 2 for x in t])
    on = loud | voiced_
    runs = np.split(np.flatnonzero(~on), np.flatnonzero(np.diff(np.flatnonzero(~on)) > 1) + 1) if (~on).any() else []
    return t, on, voiced_, [(float(t[r[0]] - STEP / 2), float(t[r[-1]] + STEP / 2)) for r in runs if len(r)]


def word_edges(cores, t, on, voiced_, silent, flip=False, voiced_end=True):
    """Word intervals from their cores. Between two cores the edge is the midpoint of the gap, unless a pause lies in
    it: a silent run of at least PAUSE_S inside the gap, the earlier word then ending where it starts and the next
    starting where it ends. Silent runs of an AMBIGUOUS length are decided the other way when FLIP (a variant for
    the sensitivity screen). The first word reaches back through sounding frames continuous with its core (the onset of
    "sh", which carries no voicing). A last word ending in a voiced sound (VOICED_END) ends with the voicing that starts
    before its core ends (a weak final vowel; sound alone after speech is mostly breath, and the last letter's place
    in the forced alignment drifts); one ending in a voiceless consonant ends with its core."""
    pause = lambda a, b: (b - a >= PAUSE_S) != (flip and AMBIGUOUS[0] <= b - a < AMBIGUOUS[1])
    edges = [[c, d] for _, c, d in cores]
    for i in range(len(cores) - 1):
        d, c = cores[i][2], cores[i + 1][1]
        inside = [(max(a, d), min(b, c)) for a, b in silent if max(a, d) < min(b, c)]
        runs = [r for r in inside if pause(*r)]
        if runs:
            a, b = max(runs, key=lambda r: r[1] - r[0])
            edges[i][1], edges[i + 1][0] = a, b
        else:
            edges[i][1] = edges[i + 1][0] = (d + c) / 2
    i = int(np.clip(np.searchsorted(t, edges[0][0]), 0, len(t) - 1))         # the frame where the first core starts
    if on[i]:
        while i > 0 and on[i - 1]:
            i -= 1
        edges[0][0] = min(edges[0][0], float(t[i]) - STEP / 2)
    if voiced_end:
        v = np.flatnonzero(voiced_ & (t >= edges[-1][0]) & (t <= edges[-1][1]))   # voiced frames in the last core
        if len(v):
            j = v[-1]
            while j < len(t) - 1 and voiced_[j + 1]:
                j += 1
            edges[-1][1] = float(t[j]) + STEP / 2
    return [(w, a, b) for (w, _, _), (a, b) in zip(cores, edges)]


def ends_voiced(text):
    """Whether the text's last sound, by espeak-ng, is voiced (a vowel or voiced consonant)."""
    last = espeak_words(text)[-1].replace("ː", "").rstrip("ˈˌ")
    return last[-1] not in VOICELESS


def stray_voicing(snd, text, variant="main"):
    """Runs of reliable voicing outside the aligned words, as (start, end) in seconds."""
    lead, tail, flip = VARIANTS[variant]
    rec = speech_part(snd, lead, tail)
    ts = tracks(rec)[0][0]
    words, _ = align(rec, text, flip)
    out = ts[(ts < words[0][1] - EPS) | (ts > words[-1][2] + EPS)]
    runs = np.split(out, np.flatnonzero(np.diff(out) > 1.5 * STEP) + 1) if len(out) else []
    return [(float(r[0]), float(r[-1])) for r in runs]


def align(rec, text, flip=False):
    """Word intervals and phone intervals of TEXT in REC: words from the forced alignment's cores (word_edges),
    phones by warping the synthetic reading's labelled word onto each recorded word (dynamic time warping)."""
    t, on, voiced_, silent = sounding(rec)
    words = [(w, max(a, rec.xmin), min(b, rec.xmax)) for w, a, b in
             word_edges(ctc_cores(rec, text), t, on, voiced_, silent, flip, ends_voiced(text))]
    for (_, a, b), (_, c, _) in zip(words, words[1:] + [("", rec.xmax, rec.xmax)]):
        if not (rec.xmin <= a < b <= c + 1e-6):
            raise ValueError(f"alignment out of order or outside the recording: {words}")
    ssnd, stg = reference(text)
    lab = [(call(stg, "Get start time of interval", 3, i), call(stg, "Get end time of interval", 3, i))
           for i in range(1, call(stg, "Get number of intervals", 3) + 1)
           if call(stg, "Get label of interval", 3, i).strip()]
    if len(lab) != len(words):
        raise ValueError(f"the synthetic reading has {len(lab)} words for {len(words)}")
    n = call(stg, "Get number of intervals", 4)
    ref_phones = [(call(stg, "Get label of interval", 4, i).strip(), call(stg, "Get start time of interval", 4, i),
                   call(stg, "Get end time of interval", 4, i)) for i in range(1, n + 1)
                  if call(stg, "Get label of interval", 4, i).strip()]
    phones = []
    for (_, a, b), (sa, sb) in zip(words, lab):
        inside = [p for p in ref_phones if sa - 1e-6 <= p[1] and p[2] <= sb + 1e-6]
        cuts = warp_times([p[2] for p in inside[:-1]], ssnd, sa, sb, rec, a, b)
        edges = [a] + cuts + [b]
        phones += [(p[0], x, y) for p, x, y in zip(inside, edges, edges[1:])]
    return words, phones


def mfcc_frames(snd, a, b):
    """(frame times, cepstra c1-c12 per frame) of SND between A and B."""
    m = call(call(snd, "Extract part", a, b, "rectangular", 1.0, "yes"), "To MFCC", 12, 0.015, 0.005, 100.0, 100.0, 0.0)
    return m.xs(), m.to_array()[1:].T


def warp_times(times, ref, sa, sb, rec, a, b):
    """Times inside the reference word [SA, SB] mapped into the recorded word [A, B]: the reference's cepstra are
    first stretched to the recorded word's length, then aligned by dynamic time warping with local slopes between
    1/2 and 2, so a word of any length ratio warps without degenerate paths."""
    rt, rc = mfcc_frames(ref, sa, sb)
    bt, bc = mfcc_frames(rec, a, b)
    n = len(bt)
    u = np.linspace(0, len(rt) - 1, n)                          # the reference stretched to n frames
    lo = np.floor(u).astype(int)
    hi = np.minimum(lo + 1, len(rt) - 1)
    stretched = rc[lo] * (1 - (u - lo))[:, None] + rc[hi] * (u - lo)[:, None]
    d = np.linalg.norm(stretched[:, None, :] - bc[None, :, :], axis=2)
    path = dtw_path(d)
    refs = np.unique(path[:, 0])
    recs = np.array([path[path[:, 0] == r, 1].mean() for r in refs])
    out = []
    for x in times:
        u = (x - rt[0]) / max(rt[-1] - rt[0], EPS) * (n - 1)     # its place in the stretched reference
        out.append(float(np.clip(np.interp(np.interp(u, refs, recs), np.arange(n), bt), a, b)))
    return sorted(out)


STEPS = ((1, 1), (1, 2), (2, 1))   # DTW steps: local slopes 1, 2 and 1/2


def step_cost(d, i, j, di, dj):
    """The cost of the step from cell (i - di, j - dj) to (i, j) of the cost table: every frame pair it passes."""
    return d[i - 1, j - 1] + (d[i - 2, j - 1] if di == 2 else 0.0) + (d[i - 1, j - 2] if dj == 2 else 0.0)


def dtw_path(d):
    """The cheapest path through the distance matrix D (n by n) from its first cell to its last, with STEPS, as the
    array of the frame pairs it passes, in order."""
    n = len(d)
    cost = np.full((n + 1, n + 1), np.inf)
    cost[0, 0] = 0.0
    move = np.zeros((n + 1, n + 1), int)
    for i in range(1, n + 1):
        for j in range(1, n + 1):
            options = [cost[i - di, j - dj] + step_cost(d, i, j, di, dj) if i >= di and j >= dj else np.inf
                       for di, dj in STEPS]
            k = int(np.argmin(options))
            cost[i, j], move[i, j] = options[k], k
    path, i, j = [], n, n
    while i > 0 and j > 0:
        di, dj = STEPS[move[i, j]]
        path += [(i - 1, j - 1)] + ([(i - 2, j - 1)] if di == 2 else []) + ([(i - 1, j - 2)] if dj == 2 else [])
        i, j = i - di, j - dj
    return np.array(sorted(path))


def movement(track, onset_t, end_t, ref_hz=None):
    """(turning points, highest, lowest) of the contour from the frame at onset_t to the last voiced frame up to
    end_t, in semitones relative to REF_HZ (the level; by default that first frame): the confirmed turning points in order, (0, ..., end), where a turn
    is confirmed when the contour reverses by at least TURN (they tell how many turns there are); highest and lowest are the observed extremes, through which SPEC.md section 7 takes
    the legs of ^r_f and _f^r, and which the ^0 test bounds. None when fewer than two voiced frames remain
    (unmeasurable, not flat)."""
    ts, fs = track
    seg = fs[(ts >= onset_t - EPS) & (ts <= end_t + EPS)]
    if len(seg) < 2:
        return None
    s = 12 * np.log2(seg / (seg[0] if ref_hz is None else ref_hz))
    pts, trend, ext = [0.0], 0, 0.0
    for x in s:
        if trend == 0:
            if abs(x) >= TURN - ST_EPS:
                trend, ext = (1 if x > 0 else -1), x
        elif (x - ext) * trend > 0:
            ext = x
        elif (ext - x) * trend >= TURN - ST_EPS:
            pts.append(float(ext))
            trend, ext = -trend, x
    pts.append(float(s[-1]))
    return tuple(pts), max(0.0, float(s.max())), min(0.0, float(s.min()))


def turn_kind(pts):
    """An estimate's shape from its confirmed turning points: net, rise-fall, fall-rise, or complex."""
    if len(pts) > 3:
        return "complex"
    if len(pts) == 3:
        return "rise-fall" if pts[1] > 0 else "fall-rise"
    return "net"


def shape(hi, lo, end):
    """rise-fall, fall-rise, net, or complex: a turn counts when the contour goes at least TURN each way; complex
    when both turns qualify (three legs or more, which an Ekphon movement cannot write)."""
    turn = TURN - ST_EPS
    rise_fall = hi >= turn and end - hi <= -turn
    fall_rise = lo <= -turn and end - lo >= turn
    if rise_fall and fall_rise:
        return "complex"
    return "rise-fall" if rise_fall else "fall-rise" if fall_rise else "net"


def onset_window(track, lo, hi):
    """(first, last) frame indices of the vowel's first WINDOW of reliable voicing: from its first voiced frame in
    [lo, hi], on through its stretch, not past the vowel's end HI; None when the vowel has no voiced frame."""
    ts, _ = track
    inside = np.flatnonzero((ts >= lo - EPS) & (ts <= hi + EPS))
    if len(inside) == 0:
        return None
    i = j = inside[0]
    while (j + 1 < len(ts) and ts[j + 1] - ts[i] < WINDOW - EPS and ts[j + 1] - ts[j] <= 1.5 * STEP
           and ts[j + 1] <= hi + EPS):
        j += 1
    return i, j


def estimate(track, lo, hi, end, key_hz):
    """(level, movement) from one pitch track. The level is the median of the vowel's first WINDOW of reliable
    voicing (onset_window); the movement starts at that window's middle, relative to the level, and runs to the last
    voiced frame up to END. (None, None) when the vowel has no voiced frame."""
    ts, fs = track
    w = onset_window(track, lo, hi)
    if w is None:
        return None, None
    level_hz, anchor_t = float(np.median(fs[w[0]:w[1] + 1])), (ts[w[0]] + ts[w[1]]) / 2
    return st(level_hz, key_hz), movement(track, anchor_t, end, level_hz)


def vowel_onset(v, prev, ts):
    """(onset, acoustic) of an anchor vowel V, after the phone PREV (None at the start). After a voiceless sound or
    at the start, the vowel begins where the voicing that reaches it begins, if that is after PREV begins: an
    acoustic landmark, which the alignment shifts leave alone. Otherwise its aligned start."""
    ts = np.asarray(ts, float)
    if len(ts) and (prev is None or prev[0][0] in VOICELESS):
        first = np.concatenate([[True], np.diff(ts) > 1.5 * STEP])
        begins = ts[np.flatnonzero(first)][np.cumsum(first) - 1]
        reach = np.flatnonzero((ts >= v[1] - EPS) & (ts <= v[2] + EPS))
        if len(reach) and (prev is None or begins[reach[0]] >= prev[1] - EPS):
            return float(begins[reach[0]]), True
    return v[1], False


def measure(snd, text, key_hz, syllables=None, variant="main"):
    """Per word: anchor vowel, interval, and (level, movement) estimates from each pitch method at each shift.
    SYLLABLES, one per word or None, anchors a word on its nth vowel (#n) instead of the stressed one."""
    lead, tail, flip = VARIANTS[variant]
    rec = speech_part(snd, lead, tail)
    words, phones = align(rec, text, flip)
    ipa = espeak_words(text)
    if len(ipa) != len(words):
        raise ValueError(f"espeak-ng gives {len(ipa)} words for {len(words)}: {ipa}")
    pa, pc = tracks(rec)
    rows = []
    for k, ((label, a, b), w_ipa) in enumerate(zip(words, ipa)):
        vowels = [p for p in phones if a - 1e-6 <= p[1] and p[2] <= b + 1e-6 and p[0][0] in VOWELS]
        n = syllables[k] if syllables else None
        v = anchor_vowel(vowels, w_ipa, label) if n is None else (vowels[n - 1] if n <= len(vowels) else None)
        row = dict(word=label, start=a, end=b, estimates=[], note=None, vowel=v[0] if v else None)
        if v is None:
            row["note"] = "anchor unresolved"
        else:
            k_v = phones.index(v)
            prev = phones[k_v - 1] if k_v > 0 else None
            onset0, acoustic0 = vowel_onset(v, prev, pa[0])
            w0 = onset_window(owned(pa, b), onset0 if acoustic0 else v[1], v[2])
            row["short"] = w0 is not None and w0[1] - w0[0] + 1 < round(WINDOW / STEP)
            for d in SHIFTS:
                hi, end = v[2] + d, min(rec.xmax, b + d)
                for p in (pa, pc):
                    onset, acoustic = vowel_onset(v, prev, p[0])
                    row["estimates"].append(estimate(owned(p, b), onset if acoustic else v[1] + d, hi, end, key_hz))
        rows.append(row)
    return rows


def owned(track, end):
    """The track without the voiced stretches that begin after END: voicing that starts after a word's end belongs
    to the next word, however far a shifted window reaches."""
    ts, fs = track
    if len(ts) == 0:
        return track
    first = np.concatenate([[True], np.diff(ts) > 1.5 * STEP])
    begins = ts[np.flatnonzero(first)][np.cumsum(first) - 1]       # each frame's stretch start
    keep = begins <= end + EPS
    return ts[keep], fs[keep]


def key_of(snd):
    return key_from(tracks(speech_part(snd))[0][1])


def key_from(f):
    """The key: the median of reliable F0 (SPEC.md section 6 default)."""
    if len(f) == 0:
        raise ValueError("no reliable F0 in the key take: no key")
    return float(np.median(f))


def pm(values):
    """Mean and half range of a set of estimates; no half range from a single estimate."""
    return float(np.mean(values)), (max(values) - min(values)) / 2 if len(values) > 1 else None


def summarize(row):
    """(level, movement, note) of a row: level = (mean, sensitivity) or None; movement = ("net", (mean, sens)) or
    (kind, (mean, sens), (mean, sens)) for rise-fall and fall-rise, or None; note = an annotation or None.
    Each estimate's shape comes from its confirmed turns; when all agree that is the shape, and when some turn and
    some do not, the turn is kept only if the averaged extremes show it too. Leg sizes come from the observed
    extremes. The shape is unresolved when it has more than one turn, or when the estimates disagree about it: their
    overshoots (how far the contour goes above or below the straight path from onset to end) differ by more than
    DISAGREE, so a rise-fall returning to its onset cannot average into a flat line; some turn up-then-down and
    others down-then-up; or some end at least TURN higher than the onset and others at least TURN lower. A spread in
    the end point alone is sensitivity, not shape."""
    complete = [(l, m) for l, m in row["estimates"] if l is not None and m is not None]
    if complete:                     # both reported: both from the same estimates, so they add up to the end pitch
        levels, moves = [l for l, _ in complete], [m for _, m in complete]
    else:
        levels, moves = [l for l, _ in row["estimates"] if l is not None], []
    level = pm(levels) if levels else None
    move, note = None, row["note"]
    if moves:
        pts = [m[0] for m in moves]
        his, los, ends = [m[1] for m in moves], [m[2] for m in moves], [q[-1] for q in pts]
        over_up = [h - max(0.0, e) for h, e in zip(his, ends)]
        over_down = [min(0.0, e) - l for l, e in zip(los, ends)]
        turns_differ = (max(over_up) - min(over_up) > DISAGREE + ST_EPS
                        or max(over_down) - min(over_down) > DISAGREE + ST_EPS)
        kinds = {turn_kind(q) for q, _, _ in moves}
        turn = next((k for k in kinds if k in ("rise-fall", "fall-rise")), None)
        kind = turn if turn and (kinds == {turn} or shape(np.mean(his), np.mean(los), np.mean(ends)) == turn) else "net"
        turns_opposed = {"rise-fall", "fall-rise"} <= kinds
        if turns_opposed or "complex" in kinds or (max(ends) >= TURN - ST_EPS and min(ends) <= ST_EPS - TURN):
            note = "movement unresolved"
        elif turns_differ:                             # the turn is disputed; the net movement is kept when every
            if net_direction(ends):                    # estimate goes at least FLAT the same way
                move, note = ("net", pm(list(ends))), "turn unresolved"
            else:
                note = "movement unresolved"
        else:
            if kind == "rise-fall":
                move = (kind, pm(list(his)), pm([e - h for h, e in zip(his, ends)]))
            elif kind == "fall-rise":
                move = (kind, pm(list(los)), pm([e - l for l, e in zip(los, ends)]))
            if kind != "net" and abs(move[2][0]) < 0.05:
                move, note = None, "movement unresolved"       # a confirmed turn whose return, peak to end, would
                                                               # be written 0.0: the notation cannot show it
            elif kind == "net":
                move = ("net", pm(list(ends)))
                if abs(move[1][0]) < 0.05 and max(max(h, -l) for _, h, l in moves) > FLAT + ST_EPS:
                    move, note = None, "movement unresolved"   # it would print ^0.0, the mark ^0, which no
                                                               # estimate may leave by more than FLAT
    return level, move, note


def net_direction(ends):
    """+1 or -1 when every end point (semitones from the level) lies at least FLAT that way, else None."""
    if all(e >= FLAT - ST_EPS for e in ends):
        return 1
    if all(e <= ST_EPS - FLAT for e in ends):
        return -1
    return None


def net_sign(row):
    """The net direction its estimates agree on (net_direction), unless one turns more than once or the turns are
    opposed: then None."""
    complete = [m for lv, m in row["estimates"] if lv is not None and m is not None]
    kinds = {turn_kind(m[0]) for m in complete}
    if not complete or "complex" in kinds or {"rise-fall", "fall-rise"} <= kinds:
        return None
    return net_direction([m[0][-1] for m in complete])


def net_movement(row):
    """Net movement of a row's summary in semitones (None when unmeasured or unresolved)."""
    _, move, _ = summarize(row)
    if move is None:
        return None
    return move[1][0] if move[0] == "net" else move[1][0] + move[2][0]


def entry(row, ratio=None, flag=None, omit=(), net=False):
    """The row as an Ekphon slot entry (level, movement, lengthening, annotation), or "." when nothing is known;
    FLAG is a further annotation; OMIT may name "level" and "movement" to leave out; NET writes the mean net
    movement of its estimates instead of its shape (with the annotation "turn unresolved")."""
    level, move, note = summarize(row)
    level = None if "level" in omit else level
    move = None if "movement" in omit else move
    if net:
        move = ("net", pm([m[0][-1] for lv, m in row["estimates"] if lv is not None and m is not None]))
        note = "turn unresolved"
    parts = [q for x_ in (note, flag) if x_ for q in x_.split("; ")]
    parts = [q for q in parts if move is not None or q != "turn unresolved"]   # no turn without a movement
    note = "; ".join(dict.fromkeys(parts)) or None                             # each annotation once
    shown = lambda v: round(v, 1) + 0.0                # rounded as written, and never -0.0
    text = f"{shown(level[0]):+.1f}" if level else ""
    if move is not None:
        if move[0] == "net":
            text += ("^" if shown(move[1][0]) >= 0 else "_") + f"{abs(shown(move[1][0])):.1f}"
        else:
            first, second = ("^", "_") if move[0] == "rise-fall" else ("_", "^")
            text += f"{first}{abs(move[1][0]):.1f}{second}{abs(move[2][0]):.1f}"
    if ratio is not None:
        text += f":{ratio:.2f}"
    if note:
        text += f'"{note}"'
    return text or "."


def sensitivity(row, omit=(), net=False):
    """Half ranges for the comment line, of what the entry writes (OMIT and NET as in entry()): "-" when not
    measured or not written, "one estimate" when only one survived."""
    half = lambda v: "one estimate" if v[1] is None else f"{v[1]:.1f}"
    level, move, _ = summarize(row)
    level = None if "level" in omit else level
    move = None if "movement" in omit else move
    if net:
        move = ("net", pm([m[0][-1] for lv, m in row["estimates"] if lv is not None and m is not None]))
    parts = [f"level {half(level)}" if level else "level -"]
    if move is None:
        parts.append("movement -")
    elif move[0] == "net":
        parts.append(f"movement {half(move[1])}")
    else:
        parts.append(f"movement {half(move[1])}/{half(move[2])}")
    return f"{row['word']} " + ", ".join(parts)


def lengthening(rows, key_rows):
    """Each word's duration against the same word in the key take, divided by the overall tempo ratio."""
    dur = lambda r: r["end"] - r["start"]
    total, key_total = sum(map(dur, rows)), sum(map(dur, key_rows))
    return [(dur(r) / dur(k)) / (total / key_total) for r, k in zip(rows, key_rows)]


def lay_out(prefixes_entries, words):
    """Align entry lines under (or over) the words: each column as wide as its widest cell."""
    widths = [max(len(w), *(len(e[i]) for _, e in prefixes_entries)) for i, w in enumerate(words)]
    line = lambda cells: "  ".join(c.ljust(n) for c, n in zip(cells, widths)).rstrip()
    out = [p + line(e) for p, e in prefixes_entries if p == "^ "]
    out.append("> " + line(words))
    out += [p + line(e) for p, e in prefixes_entries if p != "^ "]
    return "\n".join(out)


def one_line(text):
    """The text, if it is one line without indentation: the score is laid out on one text line, which would lose
    line breaks and indentation (SPEC.md section 2). Longer texts are not measured yet."""
    if text != text.strip() or any(c in text for c in "\n\r\v\f\x85\u2028\u2029"):
        raise ValueError("observe.py measures one line of text, without indentation or line breaks")
    return text


def sign_shape(row):
    """What a different alignment must not change: the level's sign and the movement's shape, as written."""
    level, move, note = summarize(row)
    sign = lambda v: 0 if round(v, 1) == 0 else (1 if v > 0 else -1)
    shape_ = None if move is None else move[0] if move[0] != "net" else ("net", sign(move[1][0]))
    return (None if level is None else sign(level[0])), (note if move is None else shape_)


def cross_check(rows, ratios, others, ref=None):
    """Entries from the main alignment, leaving out what another alignment variant disputes: a level whose sign it
    changes, a movement whose shape it changes, a lengthening it puts more than ALIGN_DUR apart (relatively); each
    with an annotation, since a disputed value must not be passed on as definite. And per variant the comment listing
    its entries where they differ, and per word the sensitivity of what was written. OTHERS maps a variant's name to its (rows, ratios). A movement whose shape is
    disputed keeps its main net and main half range when every alignment supports the direction (net_sign).
    Lengthenings are compared in seconds (REF: each word's duration in seconds at ratio 1), with P1's tolerance, the
    larger of ALIGN_DUR and ALIGN_DUR_S. A level read from less than WINDOW of voicing is flagged."""
    entries, notes, written = [], [], []
    for k, (r, x) in enumerate(zip(rows, ratios)):
        alts = [(sign_shape(o[k]), y[k]) for o, y in others.values()]
        omit = [q for q, i in (("level", 0), ("movement", 1)) if any(a[i] != sign_shape(r)[i] for a, _ in alts)]
        every = [r] + [o[k] for o, _ in others.values()]
        if "movement" in omit or any(summarize(x_)[2] == "turn unresolved" for x_ in every):
            pooled = dict(estimates=[e for x_ in every for e in x_["estimates"]])   # the turn is disputed: the net
            measured = all(any(lv is not None and m is not None for lv, m in x_["estimates"]) for x_ in every)
            net = measured and net_sign(pooled) is not None    # rule over all alignments, each of which must have
                                                               # measured the movement at least once
            omit = [q for q in omit if q != "movement"] + ([] if net else ["movement"])
        else:
            net = False
        sec = ref[k] if ref is not None else 1.0
        dur = x is not None and any(y is not None and abs(y - x) * sec > max(ALIGN_DUR * x * sec, ALIGN_DUR_S)
                                    for _, y in alts)
        flag = "; ".join([f"{q} unresolved" for q in omit] + (["duration unresolved"] if dur else [])
                         + (["level from under 30 ms of voicing"] if r.get("short") else [])) or None
        entries.append(entry(r, None if dur else x, flag, omit, net))
        written.append(sensitivity(r, omit, net))
    for name, (o, y) in others.items():
        differ = [f"{r['word']} {entry(a, z)}" for r, x, a, z in zip(rows, ratios, o, y) if entry(a, z) != entry(r, x)]
        notes.append(f"{name}: " + ("; ".join(differ) or "same entries"))
    return entries, " | ".join(notes), written


def observe(text, key_snd, snds, names):
    """The score: header with the key, then one observation fragment per recording."""
    one_line(text)
    for name in names:
        if any(c in name for c in '"\\') or not name.isprintable():
            raise ValueError(f"file name {name!r} cannot be written in a score (no escaping is defined)")
    key_hz = key_of(key_snd)
    key_rows = {v: measure(key_snd, text, key_hz, variant=v) for v in VARIANTS}
    blocks = [f'\\version "0.5"\n\\key {key_hz:.1f}Hz\n\\accent en-US:espeak-ng-{espeak_version()}\n'
              f"% key: median F0 of {names[0]}"]
    for snd, name in zip(snds, names[1:]):
        keyed = snd is not key_snd
        runs = {}
        for v in VARIANTS:
            rows = measure(snd, text, key_hz, variant=v) if keyed else key_rows[v]
            runs[v] = (rows, lengthening(rows, key_rows[v]) if keyed else [None] * len(rows))
        rows, ratios = runs.pop("main")
        dur = lambda r: r["end"] - r["start"]
        tempo = sum(map(dur, rows)) / sum(map(dur, key_rows["main"]))
        entries, differ, sens = cross_check(rows, ratios, runs, [dur(k) * tempo for k in key_rows["main"]])
        stray = stray_voicing(snd, text)
        blocks.append(f'\\observation {{ source = "{name}" method = "{METHOD}" }}\n'
                      + lay_out([("_ ", entries)], text.split()) + "\n"
                      + "% sensitivity, main alignment only, half range of up to six estimates in semitones: "
                      + "; ".join(sens) + "\n"
                      + f"% other alignments (wide: cut {VARIANTS['wide'][0]}/{VARIANTS['wide'][1]} s before/after the "
                      + "voicing; pauses: ambiguous silences decided the other way): "
                      + differ
                      + ("\n% voicing outside the words, not measured: "
                         + ", ".join(f"{a:.2f}-{b:.2f} s" for a, b in stray) if stray else ""))
    return "\n\n".join(blocks), key_hz


def selftest():
    """Unit checks on fixed estimates and tracks, then synthetic ground truth, each edit against an unedited
    resynthesis of the same synthetic sentence: raise the stressed syllable of "banana" by 4 semitones (its level must
    rise by 4, the others stay put); add a 6-semitone rise from that vowel's centre to the end of the word (its
    movement must grow by 6); stretch "banana" to 1.5 times its length (its lengthening must be 1.5 times the
    others', and the tempo-weighted mean stay 1). The key is checked against Praat's own median."""
    global CACHE
    import shutil
    import tempfile
    CACHE = tempfile.mkdtemp(prefix="ekphon-selftest-")    # a fresh cache: the first run synthesizes and saves
    failures = []

    def expect(name, got, want, tol=None):
        if tol is not None and got is None:
            ok, shown = False, f"None (want {want:+.2f} ± {tol})"
        else:
            ok = got == want if tol is None else abs(got - want) <= tol
            shown = f"{got!r} (want {want!r})" if tol is None else f"{got:+.2f} (want {want:+.2f} ± {tol})"
        print(f"  {name:<44} {shown}" + ("" if ok else "   <-- FAIL"))
        if not ok:
            failures.append(name)

    # 1. formatting and summarizing, from fixed estimates
    row = lambda ests, note=None: dict(word="w", start=0.0, end=1.0, estimates=ests, note=note)
    mv = lambda *q, hi=None, lo=None: (tuple(q), max(q) if hi is None else hi, min(q) if lo is None else lo)
    expect("entry: rise-fall", entry(row([(2.0, mv(0.0, 3.0, -2.0))] * 6)), "+2.0^3.0_5.0")
    expect("entry: fall-rise", entry(row([(-1.0, mv(0.0, -2.0, 2.0))] * 6)), "-1.0_2.0^4.0")
    expect("entry: rise with lengthening", entry(row([(0.5, mv(0.0, 2.0))] * 6), 1.25), "+0.5^2.0:1.25")
    expect("entry: fall", entry(row([(0.0, mv(0.0, -2.0))] * 6)), "+0.0_2.0")
    expect("entry: nothing measurable", entry(row([(None, None)] * 6)), ".")
    expect("entry: level without any movement", entry(row([(2.0, None)] * 3 + [(None, None)] * 3)), "+2.0")
    expect("entry: near zero is written +0.0^0.0", entry(row([(-0.01, mv(0.0, -0.01))] * 6)), "+0.0^0.0")
    expect("entry: anchor unresolved", entry(row([], "anchor unresolved")), '"anchor unresolved"')
    dissent = [(0.0, mv(0.0, 4.0, 0.0))] * 5 + [(0.0, mv(0.0, 0.2))]
    expect("entry: returning contour, one dissent", entry(row(dissent)), '+0.0"movement unresolved"')
    dissent_down = [(0.0, mv(0.0, -4.0, 0.0))] * 5 + [(0.0, mv(0.0, -0.2))]
    expect("entry: returning fall-rise, one dissent", entry(row(dissent_down)), '+0.0"movement unresolved"')
    dip = [(0.0, mv(0.0, 6.0))] * 5 + [(0.0, mv(0.0, -1.1, 6.2))]        # one estimate dips 1.1 st first: same shape
    expect("entry: rise with one small dip", entry(row(dip)), "+0.0^6.0")
    spread = [(0.0, mv(0.0, h)) for h in (9.0, 10.0, 11.0, 12.0, 13.0, 11.0)]    # straight rises, ends spread 4 st
    expect("entry: straight rise, spread end point", entry(row(spread)), "+0.0^11.0")
    opposite = [(0.0, mv(0.0, -1.6))] * 3 + [(0.0, mv(0.0, 3.6))] * 3                 # ends 1.6 lower and 3.6 higher
    expect("entry: ends in opposite directions", entry(row(opposite)), '+0.0"movement unresolved"')
    opposed = [(0.0, mv(0.0, 1.8, 0.0))] * 3 + [(0.0, mv(0.0, -1.8, 0.0))] * 3       # rise-falls against fall-rises
    expect("entry: opposite turns returning to onset", entry(row(opposed)), '+0.0"movement unresolved"')
    crossed = [(0.0, mv(0.0, 3.0, 1.0))] * 3 + [(0.0, mv(0.0, -1.5, 1.0))] * 3       # opposite turns, same end
    expect("entry: opposite turns, same end", entry(row(crossed)), '+0.0"movement unresolved"')
    mixed = [(2.0, mv(0.0, 1.0))] * 3 + [(8.0, None)] * 3                            # three without a movement
    expect("entry: level from the same estimates as movement", entry(row(mixed)), "+2.0^1.0")
    expect("sensitivity rule: half range of 1,2,3", pm([1.0, 2.0, 3.0])[1], 1.0, 1e-9)
    expect("estimates averaged: mean of 0,0,3", pm([0.0, 0.0, 3.0])[0], 1.0, 1e-9)
    expect("sensitivity rule: identical estimates", pm([2.0, 2.0])[1], 0.0, 1e-9)
    expect("sensitivity rule: one estimate", pm([2.0])[1], None)
    spread_row = row([(1.0, mv(0.0, 2.0)), (3.0, mv(0.0, 3.0))] * 3)
    expect("sensitivity comment", sensitivity(spread_row), "w level 1.0, movement 0.5")
    legs_row = row([(0.0, mv(0.0, 3.0, -2.0)), (0.0, mv(0.0, 5.0, -1.0))] * 3)   # rises 3 and 5, falls 5 and 6
    expect("sensitivity comment, two legs", sensitivity(legs_row), "w level 0.0, movement 1.0/0.5")

    # 2. estimates from fixed tracks
    ts = np.round(np.arange(0.10, 0.31, 0.01), 2)
    fs = 100.0 * 2 ** (np.arange(len(ts)) / 12)                     # one semitone up per frame
    lvl, est_move = estimate((ts, fs), 0.10, 0.20, 0.30, 100.0)          # window 0.10-0.12: median at 0.11
    def moved(semitones, step):                                     # movement() of a track given in semitones
        s = np.asarray(semitones, float)
        return movement((np.arange(len(s)) * step, 100 * 2 ** (s / 12)), 0.0, 99.0)

    def turns(semitones, step):                                     # its turning points, rounded
        return tuple(round(x, 6) for x in moved(semitones, step)[0])
    rounded = turns([0, 1, 1.8, 1.4, 0.9], 0.05)                      # a peak of 1.8 st, back by only 0.9
    expect("movement: unreturned peak is no turn", rounded, (0.0, 0.9))
    late = turns([0, 2, 4, 2.5, 3.9, 3.4], 0.05)                     # two confirmed turns, then a short fall
    expect("movement: confirmed turns survive a short last leg", late, (0.0, 4.0, 2.5, 3.4))
    expect("entry: two turns and a short last leg", entry(row([(0.0, mv(*late))] * 6)), '+0.0"movement unresolved"')
    kept = turns([0, 2, 4, 2.5, 3.4], 0.05)                           # a confirmed fall, then a small rise back
    expect("movement: a confirmed turn with a small rebound", kept, (0.0, 4.0, 3.4))
    expect("entry: a confirmed turn is written as a turn", entry(row([(0.0, mv(*kept, lo=0.0))] * 6)), "+0.0^4.0_0.6")
    expect("entry: a turn whose return rounds to 0.0", entry(row([(0.0, mv(0.0, 4.0, 3.98, lo=0.0))] * 6)), '+0.0"movement unresolved"')
    beyond = (np.arange(10) * 0.05, 100 * 2 ** (np.arange(10) / 12))   # rises on past the word's end at 0.2 s
    expect("movement stops at the word's end", round(movement(beyond, 0.0, 0.2)[0][-1], 6), 4.0, 1e-6)
    edge = (np.array([0.0, 0.1, 0.1 + 0.2]), 100 * 2 ** (np.array([0.0, 1.0, 2.0]) / 12))   # last frame at 0.30000000000000004
    expect("movement: a frame on the end edge counts", round(movement(edge, 0.0, 0.3)[0][-1], 6), 2.0, 1e-6)
    expect("level: a frame on the vowel's edge counts", estimate(edge, 0.3, 0.3, 0.3, 100.0)[0], 2.0, 1e-6)
    low_edge = (np.array([0.0, 0.3]), 100 * 2 ** (np.array([0.0, 3.0]) / 12))
    expect("level: a frame on the vowel's lower edge counts", estimate(low_edge, 0.1 + 0.2, 0.4, 0.4, 100.0)[0], 3.0, 1e-6)
    hz = lambda *st_values: 100 * 2 ** (np.array(st_values) / 12)
    near = 1 - 1e-12                                                 # exactly TURN, but for float rounding
    expect("movement: a rise of exactly 1 st starts a trend", tuple(round(x, 6) for x in movement((np.arange(3) * 0.05, hz(0.0, near, 0.0)), 0.0, 1.0)[0]), (0.0, 1.0, 0.0))
    expect("shape: a rise and fall of exactly 1 st", shape(near, 0.0, 0.0), "rise-fall")
    expect("entry: ends exactly 1 st up and 1 st down", entry(row([(0.0, mv(0.0, near))] * 3 + [(0.0, mv(0.0, -near))] * 3)), '+0.0"movement unresolved"')
    expect("movement: a reversal of exactly 1 st is a turn", tuple(round(x, 6) for x in movement((np.arange(3) * 0.05, hz(0.0, 2.0, 2.0 - near)), 0.0, 1.0)[0]), (0.0, 2.0, 1.0))
    expect("movement: its highest point is kept", round(moved([0, 1, 1.8, 1.4, 0.9], 0.05)[1], 6), 1.8, 1e-6)
    expect("movement: its lowest point is kept", round(moved([0, -1, -1.8, -1.4, -0.9], 0.05)[2], 6), -1.8, 1e-6)
    expect("estimate: a vowel with no voiced frame", estimate((ts, fs), 0.45, 0.55, 0.6, 100.0), (None, None))
    peaks = [(0.0, mv(0.0, 4.0, 2.2))] * 3 + [(0.0, mv(0.0, 3.2, hi=4.0))] * 3   # same 4 st peak; one fall too small
    expect("entry: legs through the observed peak", entry(row(peaks)), "+0.0^4.0_1.3")
    unturned = [(0.0, mv(0.0, 3.2, hi=4.0))] * 3 + [(0.0, mv(0.0, -0.8, hi=0.8))] * 3   # neither turns
    expect("entry: no turn that no estimate shows", entry(row(unturned)), "+0.0^1.2")
    back = turns([0, 1, 2, 3, 4, 3, 2, 1, 0], 0.05)                  # up 4 st and back, 50 ms a frame
    expect("movement of a returning track", back, (0.0, 4.0, 0.0))
    dip = turns([0, -1, -2, -3, -4, -3, -2, -1, 0], 0.05)            # down 4 st and back
    expect("movement of a returning dip", dip, (0.0, -4.0, 0.0))
    twice = turns([0, 1, 2, 3, 4, 3, 2, 3, 4, 5, 6], 0.05)           # up 4, down 2, up to 6: two turns
    expect("movement of a track with two turns", twice, (0.0, 4.0, 2.0, 6.0))
    expect("entry: two turns", entry(row([(0.0, mv(*twice))] * 6)), '+0.0"movement unresolved"')
    expect("movement: small reversal ignored", turns([0, 1, 2, 3, 4, 3.5, 4, 5], 0.05), (0.0, 5.0))
    shallow = [0, 1, 2, 3, 4] + [4 - 0.8 * k / 6 for k in range(1, 7)] + [3.2 + 0.8 * k / 6 for k in range(1, 7)] + [5]
    expect("movement: slow 0.8 st dip is no turn", turns(shallow, 0.05), (0.0, 5.0))
    expect("movement: plateau peak is a turn", turns([0, 1, 2, 3, 3, 2, 1, 0], 0.05), (0.0, 3.0, 0.0))

    def reliable_st(semitones):                                      # reliable() of a 10 ms track, in semitones,
        s = np.asarray(semitones, float)                            # or None if it lost any frame
        ts = np.arange(len(s)) * STEP
        out = reliable(ts, 100 * 2 ** (s / 12))[1]
        return np.round(12 * np.log2(out / 100), 6) if len(out) == len(s) else None
    rising = lambda seq: reliable_st(seq) is not None and bool(np.all(np.diff(reliable_st(seq)) >= 0))
    biggest = lambda seq: None if reliable_st(seq) is None else float(max(reliable_st(seq)))
    moved_reliably = lambda seq: None if reliable_st(seq) is None else moved(list(reliable_st(seq)), STEP)
    dip = list(range(13)) + [9.6, 10.4, 11.9, 12.8, 13.2, 13.3, 13.4]  # a 3 st dip at the /n/
    expect("reliable F0: 20 ms dip removed", rising(dip), True)
    low = [12.8, 13.2, 13.3, 13.4, 13.5]                             # 50 ms an octave low
    octave_and_dip = list(range(13)) + [9.6, 10.4, 11.9] + [x - 12 for x in low] + [13.7, 13.8, 13.9, 14.0, 14.1, 14.2]
    expect("reliable F0: dip, then 50 ms octave error", rising(octave_and_dip), True)
    held = [0.0] * 5 + [3.0] * 3 + [0.0] * 5                          # 30 ms excursion: kept
    expect("reliable F0: 30 ms excursion kept", biggest(held), 3.0, 1e-6)
    ramp = [0.9 * k for k in range(12)]                               # a steep final rise keeps its end
    expect("reliable F0: ramp unchanged", None if reliable_st(ramp) is None else float(max(abs(reliable_st(ramp) - ramp))), 0.0, 1e-6)
    two = np.concatenate([np.arange(5) * STEP, 0.09 + np.arange(5) * STEP])   # two 5-frame stretches, 50 ms apart
    gap = [0.0] * 5 + [6.0, 0.0, 0.0, 0.0, 0.0]                       # the second starts with a frame no window judges
    expect("reliable F0: median kept within stretches", list(np.round(12 * np.log2(reliable(two, 100 * 2 ** (np.array(gap) / 12))[1] / 100), 6)), gap)
    hz = np.array([100.0] * 5 + [200.0] * 5)                          # an octave higher after the gap
    expect("reliable F0: octave repair kept within stretches", list(reliable(two, hz)[1]), list(hz))
    lone = np.concatenate([np.arange(5) * STEP, [0.09]])              # a single voiced frame after a gap
    expect("reliable F0: stretch too short to judge left out", len(reliable(lone, np.array([100.0] * 5 + [209.0]))[0]), 5)
    halves = np.array([100.0] * 3 + [200.0] * 3)                      # half one octave, half the other
    expect("reliable F0: unsettled octave left out", len(reliable(np.arange(6) * STEP, halves)[0]), 0)
    spike = [0.0] * 5 + [3.0] + [0.0] * 5                            # Codex's 0-3-0 in one frame: not reliable F0
    expect("entry: 10 ms spike is flat", entry(row([(0.0, moved_reliably(spike))] * 6)), "+0.0^0.0")
    half_turned = [(0.0, mv(0.0, 1.8, 0.0))] * 3 + [(0.0, mv(0.0))] * 3   # three turn, three stay flat
    unreturned = [(0.0, mv(0.0, 0.9, hi=1.8))] * 3 + [(0.0, mv(0.0, -0.9))] * 3   # peaks of 1.8 st, no turn
    expect("entry: flat needs every excursion within 1.5 st", entry(row(unreturned)), '+0.0"movement unresolved"')
    expect("entry: flat only if every estimate is", entry(row(half_turned)), '+0.0"movement unresolved"')
    untroughed = [(0.0, mv(0.0, -0.9, lo=-1.8))] * 3 + [(0.0, mv(0.0, 0.9))] * 3   # troughs of 1.8 st, no turn
    expect("entry: flat needs every trough within 1.5 st", entry(row(untroughed)), '+0.0"movement unresolved"')
    at_flat = [(0.0, mv(0.0, 0.9, hi=2.2 - 0.7))] * 3 + [(0.0, mv(0.0, -0.9))] * 3   # peaks of 1.5 st (in floating
                                                                                    # point), returning 0.6: no turn
    expect("entry: excursion of exactly 1.5 st is flat", entry(row(at_flat)), "+0.0^0.0")
    at_disagree = [(0.0, mv(0.0, 4.4, 0.0))] * 3 + [(0.0, mv(0.0, 2.4, 0.0))] * 3   # overshoots differ by 2 st
    expect("entry: overshoots 2 st apart agree", entry(row(at_disagree)), "+0.0^3.4_3.4")
    hump = [0.0] * 5 + [1.0, 2.0, 3.0, 3.0, 3.0, 2.0, 1.0] + [0.0] * 5
    expect("entry: 70 ms hump is a turn, not flat", entry(row([(0.0, moved_reliably(hump))] * 6)), "+0.0^3.0_3.0")
    expect("level: median of the vowel's first 30 ms (st)", lvl, 1.0, 1e-9)
    odd = (ts[:5], 100.0 * 2 ** (np.array([0.0, 5.0, 0.2, 0.3, 0.4]) / 12))   # one odd frame in the window
    expect("level: the median resists one odd frame (st)", estimate(odd, 0.10, 0.14, 0.14, 100.0)[0], 0.2, 1e-9)
    expect("movement: measured from the level, not the anchor frame (st)",
           estimate(odd, 0.10, 0.14, 0.14, 100.0)[1][0][-1], 0.2, 1e-9)
    voicing = np.round(np.arange(1.18, 1.55, 0.01), 2)
    expect("vowel onset after a voiceless sound is the voicing onset",
           vowel_onset(("iː", 1.232, 1.547), ("ʃ", 0.907, 1.232), voicing), (1.18, True))
    expect("vowel onset after a voiced sound is the aligned start",
           vowel_onset(("iː", 1.232, 1.547), ("n", 0.907, 1.232), voicing), (1.232, False))
    expect("vowel onset: voicing from before the voiceless sound is not its onset",
           vowel_onset(("iː", 1.232, 1.547), ("ʃ", 1.20, 1.232), voicing), (1.232, False))
    dd = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]])
    expect("warp: a double step costs every frame it passes", (step_cost(dd, 2, 2, 1, 2), step_cost(dd, 3, 2, 2, 1)),
           (4.0 + 3.0, 6.0 + 4.0))
    expect("warp: a cheap diagonal is followed", [tuple(x) for x in dtw_path(1 - np.eye(4))],
           [(0, 0), (1, 1), (2, 2), (3, 3)])
    expect("level + movement = end pitch (st)", lvl + est_move[0][-1], st(fs[-1], 100.0), 1e-9)
    expect("alignment: keep repeated words and apostrophes", alignment_words("Go, go, don't."), ["GO", "GO", "DON'T"])
    for bad in ("105,", "COVID-19", "--", "'", "café", "cafe\u0301", ""):
        try:
            alignment_words(bad)
            refused = False
        except ValueError as exc:
            refused = bad in str(exc) and "cannot align" in str(exc)
        expect(f"alignment names unsupported input {bad!r}", refused, True)
    expect("espeak-ng reads text, not options", "eSpeak" in " ".join(espeak_words("--version")), False)
    flat200 = (ts, np.full(len(ts), 200.0))
    expect("level against another key (st)", estimate(flat200, 0.10, 0.20, 0.30, 150.0)[0], 12 * math.log2(200 / 150), 1e-9)
    try:
        key_from(np.array([]))
        no_key = "no error"
    except ValueError:
        no_key = "error"
    expect("key: no reliable F0 is an error", no_key, "error")
    expect("one voiced frame: movement unmeasured", estimate((ts[:1], fs[:1]), 0.09, 0.11, 0.30, 100.0)[1], None)
    expect("anchor: stress mark", anchor_index("ɪnˈɛvɪtəbəl"), 1)
    expect("anchor: unstressed, first full vowel", anchor_index("əbaʊt"), 1)
    expect("anchor: unstressed, reduced only", anchor_index("ðə"), 0)
    expect("anchor: stress mark between two vowels", anchor_index("kɹiːˈeɪt"), 1)
    expect("anchor: reduced vowel ᵻ counts", anchor_index("ɹᵻtˈɜːn"), 1)
    expect("anchor: vowels do not match the rules", anchor_vowel([("ɐ", 0, 1), ("æ", 1, 2)], "bɐnˈænə", "banana"), None)
    expect("anchor: a word with no letters has none", anchor_vowel([("aɪ", 0, 1)], "fˈaɪv", "5"), None)
    expect("anchor: a word with letters has one", anchor_vowel([("aɪ", 0, 1)], "fˈaɪv", "five"), ("aɪ", 0, 1))
    truth = np.array([100.0, 102, 104, 106, 108, 110, 112, 114])
    halved = truth.copy(); halved[3:5] /= 2                          # two frames tracked an octave low
    expect("octave repair: worst error (st)", float(np.max(abs(12 * np.log2(fold_octaves(halved) / truth)))), 0.0, 0.01)
    noisy = np.array([290.0, 291, 157, 156, 156, 166, 166, 177])      # hiss before the voice
    expect("octave repair leaves the voice alone (st)", float(np.max(abs(12 * np.log2(fold_octaves(noisy)[2:] / noisy[2:])))), 0.0, 0.01)

    # 3. synthetic ground truth
    text = "She ate the banana."
    base, tg = synthesize(text)
    tier_of = lambda n: [(call(tg, "Get label of interval", n, i).strip(), call(tg, "Get start time of interval", n, i),
                          call(tg, "Get end time of interval", n, i)) for i in range(1, call(tg, "Get number of intervals", n) + 1)]
    ae = [p for p in tier_of(4) if p[0] == "æ"][0]
    na_start = [p for p in tier_of(4) if p[2] == ae[1]][0][1]     # the n before æ
    banana = [w for w in tier_of(3) if w[0].startswith("banana")][0]
    centre = (ae[1] + ae[2]) / 2

    def resynth(edit=None):
        manip = call(base, "To Manipulation", 0.01, FLOOR, CEILING)
        if edit:
            edit(manip)
        return call(manip, "Get resynthesis (overlap-add)")

    def raise_vowel(manip):                                    # the syllable "na", so that the step lies before
        tier = call(manip, "Extract pitch tier")               # the vowel: a level is now read at its onset
        call(tier, "Multiply frequencies", na_start, ae[2], 2 ** (4 / 12))
        call([manip, tier], "Replace pitch tier")

    def rise_to_end(manip):
        tier = call(manip, "Extract pitch tier")
        pts = [(call(tier, "Get time from index", i), call(tier, "Get value at index", i))
               for i in range(1, call(tier, "Get number of points") + 1)]
        call(tier, "Remove points between", centre, banana[2])
        for t, v in pts:
            if centre <= t <= banana[2]:
                call(tier, "Add point", t, v * 2 ** (6 / 12 * (t - centre) / (banana[2] - centre)))
        call([manip, tier], "Replace pitch tier")

    def stretch(manip):
        dt = call("Create DurationTier", "stretch", base.xmin, base.xmax)
        for t, v in ((banana[1] - 0.001, 1.0), (banana[1], 1.5), (banana[2], 1.5), (banana[2] + 0.001, 1.0)):
            call(dt, "Add point", t, v)
        call([manip, dt], "Replace duration tier")

    control = resynth()
    key_hz = key_of(control)
    praat_median = call(pitches(speech_part(control))[0], "Get quantile", 0, 0, 0.5, "Hertz")
    expect("key against Praat's median (st)", st(key_hz, praat_median), 0.0, 0.5)
    rc = measure(control, text, key_hz)
    two_runs = (np.round(np.concatenate([np.arange(0.30, 0.405, 0.01), np.arange(0.45, 0.605, 0.01)]), 2),
                np.full(27, 100.0))
    expect("a stretch starting after the word's end is not the word's", round(float(owned(two_runs, 0.42)[0][-1]), 2),
           0.40)
    expect("a stretch starting inside the word is the word's", round(float(owned(two_runs, 0.46)[0][-1]), 2), 0.60)
    expect("last sound voiced: banana", ends_voiced("She ate the banana."), True)
    expect("last sound voiceless: cat", ends_voiced("She ate the cat."), False)
    sr, rng = 16000, np.random.default_rng(1)
    tone = lambda n: 0.3 * np.sin(2 * np.pi * 150 * np.arange(n) / sr)
    gapped = parselmouth.Sound(np.concatenate([tone(4800), np.zeros(4800), tone(4800)]) + 1e-4 * rng.standard_normal(14400),
                               sr)
    found = [(a, b) for a, b in sounding(gapped)[3] if 0.1 < a < 0.8]      # intensity smooths over ~53 ms, so
    expect("silence found between two sounds, edges within 35 ms",          # edges come up to ~27 ms inside
           len(found) == 1 and abs(found[0][0] - 0.3) <= 0.035 and abs(found[0][1] - 0.6) <= 0.035, True)
    ft = np.arange(100) * STEP + STEP / 2                           # frame centres 0.005 ... 0.995
    on = (ft > 0.10) & (ft < 0.80)                                  # sounding from 0.10 to 0.80
    near = lambda ws: [(w, round(x, 6), round(y, 6)) for w, x, y in ws]
    cores = [("a", 0.20, 0.35), ("b", 0.60, 0.70)]
    expect("edges: midpoint, ends through sounding frames", near(word_edges(cores, ft, on, on, [])),
           [("a", 0.10, 0.475), ("b", 0.475, 0.80)])
    expect("edges: a pause splits at its ends", near(word_edges(cores, ft, on, on, [(0.38, 0.56)])),
           [("a", 0.10, 0.38), ("b", 0.56, 0.80)])
    expect("edges: a short silence is a closure", near(word_edges(cores, ft, on, on, [(0.40, 0.52)])),
           [("a", 0.10, 0.475), ("b", 0.475, 0.80)])
    expect("edges: an ambiguous pause, decided the other way", near(word_edges(cores, ft, on, on, [(0.38, 0.56)], True)),
           [("a", 0.10, 0.475), ("b", 0.475, 0.80)])
    expect("edges: an ambiguous closure, decided the other way", near(word_edges(cores, ft, on, on, [(0.40, 0.52)], True)),
           [("a", 0.10, 0.40), ("b", 0.52, 0.80)])
    expect("edges: a long pause whichever way", near(word_edges(cores, ft, on, on, [(0.36, 0.59)], True)),
           [("a", 0.10, 0.36), ("b", 0.59, 0.80)])
    expect("edges: the last word does not reach through unvoiced sound (breath)",
           near(word_edges(cores, ft, on, (ft > 0.10) & (ft < 0.72), [])), [("a", 0.10, 0.475), ("b", 0.475, 0.72)])
    expect("edges: a voiced last word ends with its voicing, before a late core end",
           near(word_edges(cores, ft, on, (ft > 0.10) & (ft < 0.65), [])), [("a", 0.10, 0.475), ("b", 0.475, 0.65)])
    expect("edges: a voiceless last consonant ends with the core",
           near(word_edges(cores, ft, on, on, [], voiced_end=False)), [("a", 0.10, 0.475), ("b", 0.475, 0.70)])
    expect("edges: the first word reaches through unvoiced sound (sh)",
           near(word_edges(cores, ft, on, (ft > 0.25) & (ft < 0.80), [])), [("a", 0.10, 0.475), ("b", 0.475, 0.80)])
    expect("edges: a silent core start is not extended", near(word_edges(cores, ft, (ft > 0.25) & (ft < 0.80),
                                                                       (ft > 0.25) & (ft < 0.80), [])),
           [("a", 0.20, 0.475), ("b", 0.475, 0.80)])
    row1 = lambda lv, h: dict(word="w", start=0.0, end=1.0, estimates=[(lv, ((0.0, h), h, 0.0))] * 6, note=None)
    expect("a sign another alignment reverses is left out", cross_check([row1(1.0, 2.0)], [None],
                                                                        {"wide": ([row1(-1.0, 2.0)], [None])})[:2],
           (['^2.0"level unresolved"'], "wide: w -1.0^2.0"))
    expect("a lengthening another alignment disputes is left out", cross_check([row1(1.0, 2.0)], [1.0],
                                                                               {"pauses": ([row1(1.0, 2.0)], [1.2])},
                                                                               [0.5])[:2],
           (['+1.0^2.0"duration unresolved"'], "pauses: w +1.0^2.0:1.20"))
    expect("a lengthening within the tolerance stays", cross_check([row1(1.0, 2.0)], [1.0],
                                                                   {"pauses": ([row1(1.0, 2.0)], [1.05])}, [0.5])[0],
           ["+1.0^2.0:1.00"])
    expect("a short word's lengthening within 15 ms stays", cross_check([row1(1.0, 2.0)], [0.74],
                                                                        {"wide": ([row1(1.0, 2.0)], [0.83])},
                                                                        [0.15])[0], ["+1.0^2.0:0.74"])
    split = [(0.0, mv(0.0, 3.0, -10.0))] * 3 + [(0.0, mv(0.0, -9.0))] * 3    # a disputed rise before an agreed fall
    sw = lambda ests: dict(word="w", start=0.0, end=1.0, estimates=ests, note=None)
    expect("entry: a disputed turn keeps its agreed net fall", entry(sw(split)), '+0.0_9.5"turn unresolved"')
    weak = [(0.0, mv(0.0, 3.0, -10.0))] * 3 + [(0.0, mv(0.0, -1.0))] * 3      # one way under 1.5 st
    expect("entry: no net kept when an estimate falls less than 1.5 st", entry(sw(weak)), '+0.0"movement unresolved"')
    kept = cross_check([sw(split)], [None], {"wide": ([sw([(0.0, mv(0.0, 3.0, -10.0))] * 6)], [None])})
    expect("a net fall every alignment agrees on is kept", kept[0], ['+0.0_9.5"turn unresolved"'])
    reduced = cross_check([sw([(0.0, mv(0.0, 3.0, -10.0))] * 6)], [None], {"wide": ([sw(split)], [None])})
    expect("a resolved turn another alignment disputes is written as its net", reduced[0],
           ['+0.0_10.0"turn unresolved"'])
    expect("its sensitivity is of the net written, one value", reduced[2], ["w level 0.0, movement 0.0"])
    unres = sw([(0.0, mv(0.0, 4.0, 0.0))] * 5 + [(0.0, mv(0.0, 0.2))])
    expect("each annotation once", entry(unres, None, "movement unresolved"), '+0.0"movement unresolved"')
    expect("no turn annotation without a movement", entry(sw(split), None, "movement unresolved", ["movement"]),
           '+0.0"movement unresolved"')
    rf = sw([(0.0, mv(0.0, 3.0, -10.0))] * 6)                                # resolved rise-fall
    fr = sw([(0.0, mv(0.0, -13.0, -10.0))] * 6)                              # resolved fall-rise, same end
    expect("opposed turns across alignments keep no net", cross_check([rf], [None], {"wide": ([fr], [None])})[0],
           ['+0.0"movement unresolved"'])
    expect("a disputed turn keeps no net when another alignment barely falls",
           cross_check([sw(split)], [None], {"wide": ([sw([(0.0, mv(0.0, -1.0))] * 6)], [None])})[0],
           ['+0.0"movement unresolved"'])
    unmeasured = sw([(0.0, None)] * 6)                                        # a level, no movement
    expect("no net when the main alignment measured no movement",
           cross_check([unmeasured], [None], {"wide": ([sw(split)], [None])})[0], ['+0.0"movement unresolved"'])
    expect("no net when another alignment measured no movement",
           cross_check([sw(split)], [None], {"wide": ([unmeasured], [None])})[0], ['+0.0"movement unresolved"'])
    expect("sensitivity of a kept net movement is one value", sensitivity(sw(split), (), True),
           "w level 0.0, movement 0.5")
    expect("sensitivity of a movement left out is -", sensitivity(sw(split), ["movement"]), "w level 0.0, movement -")
    expect("a level from under 30 ms is flagged", cross_check([dict(row1(1.0, 2.0), short=True)], [None], {})[0],
           ['+1.0^2.0"level from under 30 ms of voicing"'])
    run = (np.round(np.arange(0.10, 0.205, 0.01), 2), np.full(11, 100.0))
    expect("onset window stops at the vowel's end", onset_window(run, 0.10, 0.11), (0, 1))
    expect("a size another alignment changes is only listed", cross_check([row1(1.0, 2.0)], [None],
                                                                         {"wide": ([row1(1.4, 2.6)], [None])})[:2],
           (["+1.0^2.0"], "wide: w +1.4^2.6"))
    rs, rtg = reference(text)                              # the reference reading aligned to itself
    labelled = [(call(rtg, "Get start time of interval", 3, i), call(rtg, "Get end time of interval", 3, i))
                for i in range(1, call(rtg, "Get number of intervals", 3) + 1)
                if call(rtg, "Get label of interval", 3, i).strip()]
    own_words, own_phones = align(speech_part(rs), text)
    off = [abs(own_words[0][1] - labelled[0][0]),                 # outer edges (the end may come up to 20 ms early:
           max(0.0, labelled[-1][1] - own_words[-1][2] - 0.02, own_words[-1][2] - labelled[-1][1])]   # see below)
    for (_, _, b), (_, e1), (s2, _) in zip(own_words, labelled, labelled[1:]):                 # each inner edge
        off.append(max(0.0, e1 - b, b - s2))                       # against the labels' gap between the words
    expect("word edges of the reading against its labels (ms)", 1000 * max(off), 0.0, 30.0)
    # The last word ends with its voicing by definition (word_edges); eSpeak's label also takes in the final vowel's
    # voiceless fade, up to about 40 ms in some syntheses, hence the 20 ms allowance (with the 30 ms tolerance: 50).
    lab_ph = [(call(rtg, "Get label of interval", 4, i).strip(), call(rtg, "Get start time of interval", 4, i),
               call(rtg, "Get end time of interval", 4, i)) for i in range(1, call(rtg, "Get number of intervals", 4) + 1)
              if call(rtg, "Get label of interval", 4, i).strip()]
    mid = lambda p: (p[1] + p[2]) / 2
    expect("vowel centres of the reading against its labels (ms)",
           1000 * max(abs(mid(p) - mid(q)) for p, q in zip(own_phones, lab_ph) if p[0][0] in VOWELS), 0.0, 30.0)
    expect("phones of the reading match its labels", [p[0] for p in own_phones], [q[0] for q in lab_ph])
    calls, real_estimate = [], estimate          # the last word's six estimates, assembled again here
    globals()["estimate"] = lambda *a: calls.append(a) or real_estimate(*a)
    try:
        measure(control, text, key_hz)
    finally:
        globals()["estimate"] = real_estimate
    rec = speech_part(control)
    (pa, pc), (aw, ap) = tracks(rec), align(rec, text)
    label, wa, wb = aw[-1]
    va = anchor_vowel([p for p in ap if wa - 1e-6 <= p[1] and p[2] <= wb + 1e-6 and p[0][0] in VOWELS],
                      espeak_words(text)[-1], label)
    prefix = lambda a, full: len(a) <= len(full) and np.array_equal(a, full[:len(a)])   # owned() keeps a prefix
    method = lambda tr: "ac" if prefix(tr[1], pa[1]) else "cc" if prefix(tr[1], pc[1]) else "?"
    got = sorted((method(c[0]),) + tuple(round(x, 6) for x in c[1:4]) for c in calls[-6:])
    want = sorted((m, round(va[1] + d, 6), round(va[2] + d, 6), round(min(rec.xmax, wb + d), 6))
                  for d in (-0.015, 0.0, 0.015) for m in ("ac", "cc"))           # æ follows n: aligned onset
    expect("estimates: both methods at each shift", got == want, True)
    she = [c for c in calls[-24:-18]]                       # She: its vowel follows "sh", so every shift starts
    expect("estimates: after a voiceless sound the onset is the voicing's", # where the voicing does
           [len({round(c[1], 6) for c in she if method(c[0]) == m}) for m in ("ac", "cc")], [1, 1])
    an_octave_down = [summarize(r)[0][0] for r in measure(control, text, key_hz / 2)]
    expect("levels follow the key: an octave lower key, 12 st higher levels",
           max(abs(b - summarize(a)[0][0] - 12) for a, b in zip(rc, an_octave_down)), 0.0, 1e-9)
    _REFERENCES.clear()                          # a second run must give the same entries, cache or no cache
    expect("repeat measurement identical", [entry(r) for r in measure(control, text, key_hz)] == [entry(r) for r in rc], True)
    level = lambda r: summarize(r)[0][0] if summarize(r)[0] else None
    raised = resynth(raise_vowel)
    r_rows = measure(raised, text, key_hz)
    score, _ = observe(text, control, [control, raised], ["key", "control", "raised"])
    expect("written score: sources in order", re.findall(r'source = "([^"]*)"', score), ["control", "raised"])
    expect("written score: the measured key", re.findall(r"\\key (\S+)", score), [f"{key_hz:.1f}Hz"])
    comments = [l for l in score.splitlines() if l.startswith("% sensitivity")]
    expect("written score: scope of sensitivity", [c.startswith("% sensitivity, main alignment only,") for c in comments],
           [True, True])
    expect("written score: sensitivity comments", [c.split(": ", 1)[-1] for c in comments],
           ["; ".join(sensitivity(r) for r in rc), "; ".join(sensitivity(r) for r in r_rows)])
    lines = [re.findall(r'(?:[^\s"]+|"[^"]*")+', l[2:]) for l in score.splitlines() if l.startswith("_ ")]
    texts = [l[2:].split() for l in score.splitlines() if l.startswith("> ")]
    expect("written score: words in order", texts, [text.split(), text.split()])
    for bad in ("She ate\nthe banana.", "  She ate the banana."):
        try:
            one_line(bad)
            refused = "accepted"
        except ValueError:
            refused = "refused"
        expect(f"text with a line break or indentation refused ({bad[:9]!r})", refused, "refused")
    try:
        observe(text, control, [control], ['take "1".wav', 'take "1".wav'])
        quoted = "accepted"
    except ValueError:
        quoted = "refused"
    expect("file name with a quotation mark refused", quoted, "refused")
    expect("written score: key take's entries", lines[0], [entry(r) for r in rc])
    expect("written score: entries under their words", lines[1],
           [entry(r, x) for r, x in zip(r_rows, lengthening(r_rows, rc))])
    for c, r in zip(rc, r_rows):
        lc, lr = level(c), level(r)
        expect(f"level change, {c['word']} ({c['vowel']})", None if None in (lc, lr) else lr - lc,
               4.0 if c["word"].startswith("banana") else 0.0, 1.0)
    rr = measure(resynth(rise_to_end), text, key_hz)
    before, after = net_movement(rc[-1]), net_movement(rr[-1])
    expect("movement change, banana", None if None in (before, after) else after - before, 6.0, 1.5)
    ratios = lengthening(measure(resynth(stretch), text, key_hz), rc)
    expect("lengthening, banana / others", ratios[-1] / float(np.mean(ratios[:-1])), 1.5, 0.25)
    weights = [k["end"] - k["start"] for k in rc]
    expect("lengthening, tempo-weighted mean", float(np.average(ratios, weights=weights)), 1.0, 0.02)
    shutil.rmtree(CACHE, ignore_errors=True)
    if failures:
        print("selftest FAILED:", failures)
        return 1
    print("selftest passed")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    text, paths = sys.argv[1], sys.argv[2:]
    try:
        snds = [parselmouth.Sound(p).convert_to_mono() for p in paths]
        score, _ = observe(text, snds[0], snds, [paths[0]] + paths)
        print(score)
    except (ValueError, parselmouth.PraatError, OSError) as exc:
        sys.exit(f"observe.py: {exc}")
