#!/usr/bin/env python3
"""P1, the reference performer: play one Ekphon notation line on a recording with Praat's PSOLA, then check what was
achieved (ROADMAP.md stage 2; the agreed choices are listed here).

Usage:
  perform.py TEXT CARRIER_WAV REFERENCE_WAV "ENTRIES" OUT_WAV [KEY_HZ]
      REFERENCE_WAV is the voice's neutral reading: unmarked durations, and the key unless KEY_HZ is given.
      Writes OUT_WAV and checks the samples read back from that file.
  perform.py --selftest

What P1 plays, with its declared choices where the score leaves them free:
  level      +n puts key*2^(n/12) at the anchor time: the middle of the anchor vowel's first 30 ms of voicing, found
             as observe.py finds it (after a voiceless sound the vowel starts with its voicing), so that the median
             measured there is the level. Unvalued prominence: * +3, ** +6, *0 -2; a written level wins. A word
             with neither gets 0, the key.
  movement   ^n, _n, ^0: a straight path in semitones from the anchor time to the word's last voiced frame in the
             carrier. ^r_f, _f^r: the turn divides that time in proportion to the legs, so both move at one rate,
             unless a leg would then be too brief to measure: the turn moves towards the middle, only as far as
             the smaller leg needs (turn_fraction). If the extreme would still be too brief, the level, the extreme
             and the final pitch are held, with both legs at one rate between them (turn_points).
  elsewhere  straight paths in semitones between those points; held before the first and after the last.
  :x         the word lasts x times its duration in the reference reading, times the carrier's tempo (its total
             word duration against the reference's); x = 1 when unwritten. With #n, syllable n (its vowel and the
             consonants after the previous vowel; the first also takes the word's initial consonants, the last its
             final ones) lasts x times its reference duration times tempo, and the rest of the word keeps its
             reference duration times tempo.
  #n         anchors on the word's nth vowel.
  \\sempre MARKS { ... } gives each slot inside the marks it lacks, property by property. Annotations are ignored, so
  an observation's "movement unresolved" leaves that movement unwritten.
Not played, refused: @VARIETY, /IPA/, <spoken = ...>, boundaries, dynamics and hairpins, other commands. Intensity is
left as recorded.

The check (provisional: a screen, not acoustic conformance). observe.py measures the output with the same key; its
sensitivity (half range of up to six estimates) stands in for the measurement resolution. A level within 1 st and a
movement leg within 1.5 st pass; a wrong sign fails; a target smaller than the sensitivity, a result met or missed
only within it, a missing sensitivity or an unresolved measurement is undecided. A movement must have the asked
shape; ^0 needs every estimate's excursion within 1.5 st.

Timing has three rows per word. When words run together the aligner infers the shared boundary.
  duration       within 10% or 15 ms, whichever is larger, of the target in seconds (no tempo renormalisation). An
                 inferred edge may lie anywhere between the two words' cores: the duration passes only if every such
                 place passes and fails if none does. A disputed alignment makes duration undecided. A plan that
                 misses the target always fails. Cores are assumed to lie inside their words.
                 Syllable edges inside a word are inferred too, and are taken as good to 15 ms at best.
  alignment      a check of the measurement: the output's word edges within 30 ms of where the same rule puts them
                 on the carrier's evidence mapped through P1's duration tier (cores with cores, pauses with pauses).
                 An inferred edge against a heard one fails if they cannot meet within 30 ms, else is undecided.
  voicing edges  a check of the playback, without the aligner's edges in the output: the first and last frames of the
                 carrier's voiced stretches within 30 ms of their planned times. An edge with no counterpart, or a
                 word with none, is undecided. It does not say where a word ends inside a gap or in running voice.
"""
import os
import re
import sys

import numpy as np
import parselmouth
from parselmouth.praat import call

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import observe as ob  # noqa: E402

PROMINENCE = {"*": 3.0, "**": 6.0, "*0": -2.0}
LEVEL_TOL, MOVE_TOL = 1.0, ob.FLAT        # SPEC.md section 7: levels ±1 st, movements ±1.5 st
DUR_REL, DUR_ABS, ALIGN_TOL = 0.10, 0.015, 0.030
EDGE = 0.0005                             # seconds: duration-tier corners
SUPPORT = (2 * ob.BLIP + 1) * ob.STEP     # seconds: the reliable-F0 median's full window (SPEC.md section 7)
PHONE_RES = max(ob.SHIFTS)                # seconds: the least uncertainty of an edge between phones
TURN_HOLD = (ob.BLIP + 1) * ob.STEP       # seconds: always holds three frames, a majority of the median's window
END_HOLD = PHONE_RES + ob.STEP            # seconds: how far inside a movement either of its ends may be read
EVENTS = ("prom", "level", "move", "len")  # what \sempre passes on
TOKEN = re.compile(r'(?:[^\s"]+|"[^"]*")+')
NUM = r"[0-9]+(?:\.[0-9]+)?"
ENTRY = re.compile(rf'^(?:#(?P<syl>[1-9][0-9]*))?(?P<prom>\*\*|\*0|\*)?(?P<level>[+-]{NUM})?'
                   rf'(?P<move>(?:[\^_]{NUM}){{1,2}})?(?::(?P<len>{NUM}))?(?P<note>"[^"]*")?$')


def parse_entry(tok):
    """One slot entry as dict(syl, prom, level, move, len); move is a tuple of signed legs in semitones."""
    blank = dict(syl=None, prom=None, level=None, move=None, len=None)
    if tok == ".":
        return blank
    m = ENTRY.match(tok)
    if not m or not any(m.group(k) for k in ("syl", "prom", "level", "move", "len", "note")):
        raise ValueError(f"P1 does not play {tok!r}")
    legs = tuple(float(x[1:]) * (1 if x[0] == "^" else -1) for x in re.findall(rf"[\^_]{NUM}", m["move"] or ""))
    if len(legs) == 2 and (legs[0] == 0 or legs[1] == 0 or (legs[0] > 0) == (legs[1] > 0)):
        raise ValueError(f"{tok!r}: a turn needs two nonzero legs in opposite directions")
    x = float(m["len"]) if m["len"] else None
    if x is not None and x <= 0:
        raise ValueError(f"{tok!r}: lengthening must be positive")
    return dict(syl=int(m["syl"]) if m["syl"] else None, prom=m["prom"],
                level=float(m["level"]) if m["level"] else None, move=legs or None, len=x)


def parse(line, nwords):
    """The slots of one notation line (prefix removed), with \\sempre scopes resolved."""
    toks, slots, stack, i = TOKEN.findall(line), [], [], 0
    while i < len(toks):
        t = toks[i]
        if t == "\\sempre":
            if i + 2 >= len(toks) or toks[i + 2] != "{":
                raise ValueError("P1 plays \\sempre only as \\sempre MARKS { ... }")
            stack.append(parse_entry(toks[i + 1]))
            i += 3
            continue
        if t == "}":
            if not stack:
                raise ValueError("unmatched }")
            stack.pop()
            i += 1
            continue
        if t.startswith(("\\", "|", "{")) or "\\" in t:
            raise ValueError(f"P1 does not play {t!r}")
        e = parse_entry(t)
        for scope in reversed(stack):              # inner scopes first; the slot's own marks win over all
            for k in EVENTS:
                if e[k] is None:
                    e[k] = scope[k]
        slots.append(e)
        i += 1
    if stack:
        raise ValueError("unclosed {")
    if len(slots) != nwords:
        raise ValueError(f"slot check: {len(slots)} slots for {nwords} words")
    return slots


def level_of(e):
    """(level in semitones, 'direction' or 'default')."""
    if e["level"] is not None:
        return e["level"], "direction"
    if e["prom"] is not None:
        return PROMINENCE[e["prom"]], "direction"
    return 0.0, "default"


def word_info(words, phones, ipa):
    out = []
    for (label, a, b), w_ipa in zip(words, ipa):
        ph = [p for p in phones if a - 1e-6 <= p[1] and p[2] <= b + 1e-6]
        out.append(dict(word=label, start=a, end=b, phones=ph, ipa=w_ipa,
                        vowels=[p for p in ph if p[0][0] in ob.VOWELS]))
    return out


def edge_bounds(words, cores):
    """Per word, [(earliest, latest) start, (earliest, latest) end]. Two words that share an edge have no pause between
    them: observe.word_edges put it midway between their cores, and it may lie anywhere from one core to the other.
    An outer edge left at its core has no limit outward. The other edges were heard (the ends of a pause, of the
    first sound or of the last voicing) and have no range."""
    bounds = [[(a, a), (b, b)] for _, a, b in words]
    for i in range(len(words) - 1):
        if words[i][2] == words[i + 1][1]:
            bounds[i][1] = bounds[i + 1][0] = (cores[i][2], cores[i + 1][1])
    if words[0][1] == cores[0][1]:
        bounds[0][0] = (-np.inf, words[0][1])
    if words[-1][2] == cores[-1][2]:
        bounds[-1][1] = (words[-1][2], np.inf)
    return bounds


def analyse(snd, text):
    """The recording cut to its speech (time from 0), its words with phones, and its reliable F0 (autocorrelation)."""
    rec = ob.speech_part(snd)
    rec = call(rec, "Extract part", rec.xmin, rec.xmax, "rectangular", 1.0, "no")
    words, phones = ob.align(rec, text)
    ipa = ob.espeak_words(text)
    if len(ipa) != len(words):
        raise ValueError(f"espeak-ng gives {len(ipa)} words for {len(words)}")
    return dict(rec=rec, words=word_info(words, phones, ipa), phones=phones, track=ob.tracks(rec)[0],
                bounds=edge_bounds(words, ob.ctc_cores(rec, text)))


def anchor(w, syl):
    if syl is not None:
        if syl > len(w["vowels"]):
            raise ValueError(f"{w['word']}: no syllable {syl}")
        return w["vowels"][syl - 1]
    v = ob.anchor_vowel(w["vowels"], w["ipa"], w["word"])
    if v is None:
        raise ValueError(f"{w['word']}: anchor unresolved")
    return v


def syllable(w, n):
    """(start, end) of syllable n: its vowel and the consonants after the previous vowel."""
    vs = w["vowels"]
    if n > len(vs):
        raise ValueError(f"{w['word']}: no syllable {n}")
    return (w["start"] if n == 1 else vs[n - 2][2]), (w["end"] if n == len(vs) else vs[n - 1][2])


def turn_fraction(first, second, span):
    """Where the turn between legs of FIRST and SECOND semitones falls in a movement lasting SPAN seconds (0 to 1):
    at one rate, unless a leg would then show for less than SUPPORT. The first leg shows while the contour is TURN or
    more from the opening level, on both sides of the turn; the second while it is TURN or more back from the turn.
    Assume continuous voicing and uniform stretching within each leg. Move towards the middle only as far as
    needed. A leg of TURN or less gives no time beyond the threshold, so keep the original proportions."""
    q = first / (first + second)
    if min(first, second) <= ob.TURN:
        return q
    need = SUPPORT / span
    latest = 1 - need / (1 - ob.TURN / second)
    if first >= second:
        return min(q, max(latest, 0.5))
    # For a smaller first leg, time above threshold is the sum of the approach and return portions.
    # Solve q * (first - TURN) / first + (1 - q) * coming = need for the earliest turn.
    coming = (first - ob.TURN) / second
    earliest = (need - coming) * first / (coming * (second - first))
    return max(q, min(earliest, latest, 0.5))


def turn_points(legs, span):
    """Points between the anchor and the end of a turn of signed LEGS (semitones) lasting SPAN seconds, as (seconds
    after the anchor, semitones from the level). Straight legs meeting at turn_fraction stay when the contour is
    within the smaller leg less TURN of the extreme for TURN_HOLD: three frames then show both legs. Otherwise hold
    the level, the extreme and the final pitch, and join them at one rate. If less than two frames would be left for
    the joins, shorten all the holds in proportion. Keep straight legs when holding cannot help: a leg of TURN or
    less has no margin beyond the threshold, and three frames span two steps."""
    first, second = map(abs, legs)
    q, spare = turn_fraction(first, second, span), min(first, second) - ob.TURN
    near = span * spare * (q / first + (1 - q) / second)       # seconds within SPARE of the extreme
    holds = TURN_HOLD + 2 * END_HOLD
    ramps = max(span - holds, 2 * ob.STEP)
    share = (span - ramps) / holds                             # of each hold: 1 when all fit
    if spare <= 0 or near >= TURN_HOLD or share * TURN_HOLD < 2 * ob.STEP:
        return [(span * q, legs[0])]
    leave, final = share * END_HOLD, span - share * END_HOLD
    reach = leave + ramps * first / (first + second)
    return [(leave, 0.0), (reach, legs[0]), (reach + share * TURN_HOLD, legs[0]), (final, sum(legs))]


def points(car, slots, dpts):
    """Pitch targets (carrier time, semitones from the key), in time order. The duration tier's points DPTS give the
    performed word's clock, on which a turn is placed (SPEC.md section 4.2)."""
    ts, _ = car["track"]
    pts = []
    for w, e in zip(car["words"], slots):
        v = anchor(w, e["syl"])
        k = car["phones"].index(v)
        onset, acoustic = ob.vowel_onset(v, car["phones"][k - 1] if k > 0 else None, ts)
        win = ob.onset_window(car["track"], onset if acoustic else v[1], v[2])
        if win is None:
            raise ValueError(f"{w['word']}: no voiced frame in the anchor vowel to carry a level")
        tc, (lv, _) = (ts[win[0]] + ts[win[1]]) / 2, level_of(e)
        pts.append((tc, lv))
        if e["move"]:
            after = ts[(ts > tc + ob.EPS) & (ts <= w["end"] + ob.EPS)]
            if len(after) == 0:
                raise ValueError(f"{w['word']}: no voiced frame after the anchor to carry a movement")
            te = float(after[-1])
            if len(e["move"]) == 1:
                pts.append((te, lv + e["move"][0]))
            else:
                a, b = warp(dpts, tc), warp(dpts, te)
                pts += [(unwarp(dpts, a + t), lv + x) for t, x in turn_points(e["move"], b - a)]
                pts.append((te, lv + sum(e["move"])))
    if any(b[0] <= a[0] for a, b in zip(pts, pts[1:])):
        raise ValueError("pitch targets out of time order")
    return pts


def pitch_values(rec, pts):
    """The pitch tier's (time, semitones): every 10 ms and at each target, straight between targets, held outside."""
    t = np.union1d(np.arange(rec.xmin, rec.xmax, ob.STEP), [p[0] for p in pts])
    return t, np.interp(t, [p[0] for p in pts], [p[1] for p in pts])


def durations(car, ref, slots):
    """Duration segments (start, end, factor) in carrier time, and per word the target seconds and the marked
    syllable as (n, target seconds, carrier start, carrier end) or None."""
    dur = lambda w: w["end"] - w["start"]
    tempo = sum(map(dur, car["words"])) / sum(map(dur, ref["words"]))
    segs, targets = [], []
    for wc, wr, e in zip(car["words"], ref["words"], slots):
        x = e["len"] if e["len"] is not None else 1.0
        if e["syl"] is not None and e["len"] is not None:
            (cs, ce), (rs, re_) = syllable(wc, e["syl"]), syllable(wr, e["syl"])
            rest_c, rest_r = dur(wc) - (ce - cs), dur(wr) - (re_ - rs)
            if (rest_c > EDGE * 4) != (rest_r > EDGE * 4):
                raise ValueError(f"{wc['word']}: the carrier and the reference split the word differently")
            syl_target = x * (re_ - rs) * tempo
            f_rest = rest_r * tempo / rest_c if rest_c > EDGE * 4 else 1.0
            segs += [s for s in ((wc["start"], cs, f_rest), (cs, ce, syl_target / (ce - cs)), (ce, wc["end"], f_rest))
                     if s[1] - s[0] > EDGE * 4]
            targets.append((rest_r * tempo + syl_target, (e["syl"], syl_target, cs, ce)))
        else:
            d = x * dur(wr) * tempo
            segs.append((wc["start"], wc["end"], d / dur(wc)))
            targets.append((d, None))
    return segs, targets


def duration_points(rec, segs):
    """Duration-tier points: each segment's factor between corners EDGE inside it, 1 in gaps and at the ends."""
    pts, last = [(rec.xmin, 1.0)], rec.xmin
    for s, e, f in sorted(segs):
        if s - last > 2 * EDGE:
            pts += [(last + EDGE, 1.0), (s - EDGE, 1.0)]
        pts += [(s + EDGE, f), (e - EDGE, f)]
        last = e
    if rec.xmax - last > 2 * EDGE:
        pts.append((last + EDGE, 1.0))
    pts.append((rec.xmax, 1.0))
    return pts


def warp(dpts, t):
    """Output time of carrier time t under the duration tier (the integral of its straight segments)."""
    xs, vs = np.array([p[0] for p in dpts]), np.array([p[1] for p in dpts])
    grid = np.concatenate([xs[xs < t], [t]])
    vals = np.interp(grid, xs, vs)
    return float(xs[0] + np.sum(np.diff(grid) * (vals[1:] + vals[:-1]) / 2))


def unwarp(dpts, u):
    """Carrier time of output time u: warp's inverse, exact wherever the factor is constant (all but 1 ms corners)."""
    xs = [p[0] for p in dpts]
    return float(np.interp(u, [warp(dpts, x) for x in xs], xs))


def voicing_edges(ts):
    """(first frames, last frames) of the voiced stretches of a track with frame times TS."""
    if len(ts) == 0:
        return np.array([]), np.array([])
    cut = np.flatnonzero(np.diff(ts) > 1.5 * ob.STEP)
    return ts[np.concatenate([[0], cut + 1])], ts[np.concatenate([cut, [len(ts) - 1]])]


def perform(carrier_snd, text, line, reference_snd, key_hz, seed=1):
    """(output sound, targets) for one notation line played on the carrier. Praat's overlap-add draws random
    periods in voiceless stretches; the seed makes the output repeatable, so the clip checked is the clip heard.
    A target's times are planned output times: "start" and "end" are ranges (edge_bounds), "planned" the word's
    duration under the duration tier, "voicing" the first and the last frames of voiced stretches in the word."""
    car = analyse(carrier_snd, text)
    ref = car if reference_snd is carrier_snd else analyse(reference_snd, text)
    slots = parse(line, len(car["words"]))
    segs, dtargets = durations(car, ref, slots)
    dpts = duration_points(car["rec"], segs)
    pts = points(car, slots, dpts)
    manip = call(car["rec"], "To Manipulation", 0.01, ob.FLOOR, ob.CEILING)
    tier = call("Create PitchTier", "score", car["rec"].xmin, car["rec"].xmax)
    for t, s in zip(*pitch_values(car["rec"], pts)):
        call(tier, "Add point", float(t), float(key_hz * 2 ** (s / 12)))
    call([manip, tier], "Replace pitch tier")
    dtier = call("Create DurationTier", "score", car["rec"].xmin, car["rec"].xmax)
    for t, f in dpts:
        call(dtier, "Add point", float(t), float(f))
    call([manip, dtier], "Replace duration tier")
    parselmouth.praat.run(f"random_initializeWithSeedUnsafelyButPredictably ({int(seed)})")
    out = call(manip, "Get resynthesis (overlap-add)")
    mapped = lambda bounds: tuple(warp(dpts, x) if np.isfinite(x) else x for x in bounds)
    stretches = voicing_edges(car["track"][0])
    targets = []
    for w, e, (d, syl), (start, end) in zip(car["words"], slots, dtargets, car["bounds"]):
        lv, source = level_of(e)
        voicing = [[warp(dpts, x) for x in ts if w["start"] - ob.EPS <= x <= w["end"] + ob.EPS] for ts in stretches]
        targets.append(dict(word=w["word"], level=lv, source=source, legs=e["move"], duration=d, syl=e["syl"],
                            start=mapped(start), end=mapped(end),
                            planned=warp(dpts, w["end"]) - warp(dpts, w["start"]), voicing=voicing,
                            syllable=None if syl is None else (syl[0], syl[1], warp(dpts, syl[2]), warp(dpts, syl[3]))))
    return out, targets


def save_wav(out, path):
    """Return the samples the listener gets, including WAV quantization."""
    out.save(path, parselmouth.SoundFileFormat.WAV)
    return parselmouth.Sound(path)


def judge(target, measured, sens, tol):
    """pass, fail or undecided, by SPEC.md section 7 with the sensitivity as a provisional resolution."""
    if measured is None or sens is None:
        return "undecided"
    if target != 0:
        if abs(target) < sens:
            return "undecided"                     # smaller than the screen resolves
        if measured * target <= 0 or abs(measured) <= sens:     # the sign must be resolved, and right
            return "fail" if measured * target < 0 and abs(measured) > sens else "undecided"
    err = abs(measured - target)
    if err + sens <= tol:
        return "pass"
    return "fail" if err - sens > tol else "undecided"


def movement_verdicts(legs, row, move, note):
    """(quantity, target, measured, verdict) per leg; ^0 has one quantity, "movement"."""
    complete = [m for lv, m in row["estimates"] if lv is not None and m is not None]
    if legs == (0.0,):                             # ^0: every point within tolerance of the onset
        ex = [max(h, -lo) for _, h, lo in complete]
        if len(ex) < 2:
            return [("movement", 0.0, None, "undecided")]
        within = [x <= MOVE_TOL + ob.ST_EPS for x in ex]
        verdict = ("fail" if not any(within) else
                   "pass" if all(within) and note != "movement unresolved" else "undecided")
        return [("movement", 0.0, max(ex), verdict)]
    names = [f"movement leg {i + 1}" for i in range(len(legs))]
    if move is None or note == "turn unresolved":
        return [(n, leg, note, "undecided") for n, leg in zip(names, legs)]
    want = "net" if len(legs) == 1 else ("rise-fall" if legs[0] > 0 else "fall-rise")
    if move[0] != want:
        return [(n, leg, move[0], "fail") for n, leg in zip(names, legs)]
    return [(n, leg, got[0], judge(leg, got[0], got[1], MOVE_TOL)) for n, leg, got in zip(names, legs, move[1:])]


def check(out, text, targets, key_hz):
    """Per word and quantity: (word, quantity, target, measured, verdict), from the main alignment; a verdict another
    alignment variant (observe.VARIANTS) would change is undecided."""
    main = verdicts(out, text, targets, key_hz, "main")
    for v in ob.VARIANTS:
        if v != "main":
            main = merge(main, verdicts(out, text, targets, key_hz, v))
    return main


def merge(main, other):
    """Compare the same ordered targets, including separate occurrences of an identical word."""
    if len(main) != len(other):
        raise ValueError(f"alignments returned different verdict counts ({len(main)} and {len(other)})")
    result = []
    for r, alt in zip(main, other):
        if r[:3] != alt[:3]:
            raise ValueError(f"alignments disagree on target {len(result) + 1}: {r[:3]} vs {alt[:3]}")
        if r[4] != alt[4] and not r[4].startswith("undecided"):
            r = r[:4] + (f"undecided (alignments: {r[4]} / {alt[4]})",)
        result.append(r)
    return result


def worst(results):
    return next((v for v in ("fail", "undecided") if v in results), "pass")


def place(bounds):
    """Where observe.word_edges puts an edge with this range: midway, or at the core when one side has no limit."""
    lo, hi = bounds
    return hi if lo == -np.inf else lo if hi == np.inf else (lo + hi) / 2


def edge_verdict(planned, found):
    """(seconds apart, verdict) of a word edge, from its planned range and its range in the output. Two inferred or
    two heard edges are compared by the same rule. An inferred edge against a heard one is judged by their ranges."""
    if (planned[0] < planned[1]) == (found[0] < found[1]):
        off = float(abs(place(found) - place(planned)))
        return off, "pass" if off <= ALIGN_TOL + ob.EPS else "fail"
    off = float(max(0.0, planned[0] - found[1], found[0] - planned[1]))
    return off, "fail" if off > ALIGN_TOL + ob.EPS else "undecided"


def duration_verdict(target, planned, lo, hi, aligned):
    """Compare the full range of possible durations with the target when the alignment supports it.
    Check P1's own plan even when we cannot judge the audio."""
    tol = max(DUR_REL * target, DUR_ABS) + ob.EPS
    if abs(planned - target) > tol:
        return "fail"
    if not aligned:
        return "undecided"
    if hi < target - tol or lo > target + tol:
        return "fail"
    return "pass" if target - tol <= lo and hi <= target + tol else "undecided"


def duration_row(word, quantity, target, planned, start, end, aligned):
    lo, hi = float(end[0] - start[1]), float(end[1] - start[0])
    return (word, quantity, target, lo if lo == hi else (lo, hi),
            duration_verdict(target, planned, lo, hi, aligned))


def syllable_bounds(w, n, start, end):
    """The ranges of syllable n's edges: the word's own at its ends, PHONE_RES each way inside it."""
    s, e = syllable(w, n)
    return (start if n == 1 else (s - PHONE_RES, s + PHONE_RES),
            end if n == len(w["vowels"]) else (e - PHONE_RES, e + PHONE_RES))


def moved(edge, planned, found):
    """Seconds from a planned voicing edge to its counterpart: the nearest edge found, if this is also the planned edge
    nearest to that one. None without a counterpart (voicing lost or joined, which is not a time)."""
    if len(found) == 0:
        return None
    f = found[np.argmin(np.abs(found - edge))]
    return float(f - edge) if planned[np.argmin(np.abs(planned - f))] == edge else None


def voicing_verdict(mine, planned, found):
    """(largest offset, verdict) of one word's voicing edges MINE, among all those PLANNED and FOUND; each argument
    is a pair, first frames and last frames."""
    offs = [moved(x, p, f) for m, p, f in zip(mine, planned, found) for x in m]
    seen = [abs(x) for x in offs if x is not None]
    largest = max(seen) if seen else None
    if any(x > ALIGN_TOL + ob.EPS for x in seen):
        return largest, "fail"
    if not offs or None in offs:
        return largest, "undecided"
    return largest, "pass"


def verdicts(out, text, targets, key_hz, variant):
    rows = ob.measure(out, text, key_hz, [t["syl"] for t in targets], variant)
    lead, tail, flip = ob.VARIANTS[variant]
    rec = ob.speech_part(out, lead, tail)
    words, phones = ob.align(rec, text, flip)
    info = word_info(words, phones, ob.espeak_words(text))
    bounds = edge_bounds(words, ob.ctc_cores(rec, text))
    planned = [np.array([x for t in targets for x in t["voicing"][k]]) for k in (0, 1)]
    found = voicing_edges(ob.tracks(rec)[0][0])
    res = []
    for t, row, w, (start, end) in zip(targets, rows, info, bounds, strict=True):
        level, move, note = ob.summarize(row)
        res.append((w["word"], f"level ({t['source']})", t["level"], level[0] if level else None,
                    judge(t["level"], *(level or (None, None)), LEVEL_TOL)))
        if t["legs"] is not None:
            res += [(w["word"],) + v for v in movement_verdicts(t["legs"], row, move, note)]
        offs, results = zip(edge_verdict(t["start"], start), edge_verdict(t["end"], end))
        aligned = worst(results) == "pass"
        res.append(duration_row(w["word"], "duration", t["duration"], t["planned"], start, end, aligned))
        res.append((w["word"], "alignment", 0.0, max(offs), worst(results)))
        res.append((w["word"], "voicing edges", 0.0) + voicing_verdict(t["voicing"], planned, found))
        if t["syllable"] is not None:
            n, target, s, e = t["syllable"]
            res.append(duration_row(w["word"], f"syllable {n} duration", target, e - s,
                                    *syllable_bounds(w, n, start, end), aligned))
    return res


def show(res):
    """The table of verdicts: pitch in semitones, timing in milliseconds, fine enough to show a miss as a miss."""
    def fmt(q, v):
        if v is None or isinstance(v, str):
            return v or "-"
        if q.startswith(("level", "movement")):
            return f"{v:+.2f}"
        return " to ".join(f"{1000 * x:.1f}" for x in (v if isinstance(v, tuple) else (v,))) + " ms"
    return "\n".join(f"  {w:<10} {q:<24} target {fmt(q, t):<16} measured {fmt(q, m):<19} {v}"
                     for w, q, t, m, v in res)


def selftest():
    """Parser, targets and judging from fixed inputs; then lines played on Praat's eSpeak reading (no private
    audio) and checked, with a key 4 st above the voice's own so that a performer ignoring the key is caught."""
    failures = []

    def expect(name, got, want):
        ok = got == want
        print(f"  {name:<52} {got!r}" + ("" if ok else f"   <-- FAIL (want {want!r})"))
        if not ok:
            failures.append(name)

    def refused(line, n=4):
        try:
            parse(line, n)
            return False
        except ValueError:
            return True

    # 1. parsing
    e = parse(". +2^3 *0 #2**^4_5:1.25", 4)
    expect("parse: empty slot", e[0], dict(syl=None, prom=None, level=None, move=None, len=None))
    expect("parse: level and rise", (e[1]["level"], e[1]["move"]), (2.0, (3.0,)))
    expect("parse: syllable, prominence, turn, lengthening", (e[3]["syl"], e[3]["prom"], e[3]["move"], e[3]["len"]),
           (2, "**", (4.0, -5.0), 1.25))
    o = parse('+7.7:0.88"movement unresolved" -2.2_1.7:1.17 +0.0^0.0 -0.8_1.5^1.1:0.96', 4)
    expect("parse: observation, annotation dropped", (o[0]["level"], o[0]["move"], o[0]["len"]), (7.7, None, 0.88))
    expect("parse: fall-rise legs", o[3]["move"], (-1.5, 1.1))
    expect("parse: written zero is ^0", o[2]["move"], (0.0,))
    s = parse("**^4:1.2  \\sempre *0 {  .    .    _2 }", 4)
    expect("parse: \\sempre fills an empty slot", s[1]["prom"], "*0")
    expect("parse: \\sempre merges by property", (s[3]["prom"], s[3]["move"]), ("*0", (-2.0,)))
    expect("parse: own marks win over \\sempre", parse("\\sempre *^2 { +1 . . _3 }", 4)[3]["move"], (-3.0,))
    for bad in ("@en-GB . . .", "/x/ . . .", "<a = .> . . .", ". | . . .", ".\\p . . .", "\\tempo 0.8 . . . .",
                ". ^3^2 . .", ". ^0_2 . .", ". . .", "\\sempre * . . . .", ". { . . . }", ". :0 . ."):
        expect(f"parse refuses {bad!r}", refused(bad), True)

    # 2. targets
    expect("levels: unvalued prominence and default",
           [level_of(x) for x in parse("* ** *0 .", 4)],
           [(3.0, "direction"), (6.0, "direction"), (-2.0, "direction"), (0.0, "default")])
    expect("levels: a written level wins", level_of(parse("*-1 . . .", 4)[0]), (-1.0, "direction"))
    ph = [("ʃ", 0.0, 0.1), ("a", 0.1, 0.2), ("b", 0.2, 0.4), ("n", 0.4, 0.5), ("a", 0.5, 0.6), ("d", 0.6, 1.0)]
    fake = dict(track=(np.round(np.arange(0.1, 1.005, 0.01), 2), np.full(91, 100.0)), phones=ph,
                words=[dict(word="ab", start=0.0, end=0.4, ipa="ˈab", vowels=[ph[1]]),
                       dict(word="ad", start=0.4, end=1.0, ipa="ˈad", vowels=[ph[4]])])
    even = lambda factor: [(0.0, factor), (1.0, factor)]
    expect("points: anchors at the onset windows, turn at one rate, end at the last voiced frame",
           [(round(t, 6), v) for t, v in points(fake, parse(". +1^3_2", 2), even(1.0))],
           [(0.11, 0.0), (0.51, 1.0), (0.804, 4.0), (1.0, 2.0)])
    def shown_for(a, b, span):                     # seconds each leg shows, sampled from the path itself
        q, u = turn_fraction(a, b, span), np.linspace(0, 1, 20001)
        path = np.interp(u, [0, q, 1], [0, a, a - b])
        return (round(span * float(np.mean(path >= ob.TURN)), 3),
                round(span * float(np.mean((u > q) & (path <= a - ob.TURN))), 3))
    expect("turn: enough support keeps one rate",
           [turn_fraction(3.0, 2.0, 0.49), turn_fraction(4.0, 3.0, 0.3)], [3 / 5, 4 / 7])
    expect("turn: a small first leg shows for 50 ms, no more", shown_for(2.0, 8.0, 0.2)[0], 0.05)
    expect("turn: a small last leg shows for 50 ms, no more", shown_for(8.0, 2.0, 0.3)[1], 0.05)
    expect("turn: never past the middle", turn_fraction(1.2, 10.0, 0.2), 0.5)
    expect("turn: a leg of 1 st moves nothing", turn_fraction(1.0, 9.0, 0.2), 0.1)
    expect("turn: support is counted in output time",
           round(points(fake, parse(". +1^2_8", 2), even(0.4))[2][0], 6), 0.68)
    def legs_read(legs, span, phase, inset):       # by observe.py, frames PHASE late, both ends read INSET inside
        ts = phase + ob.STEP * np.arange(-10, round(span / ob.STEP) + 1)
        ts = ts[ts <= span - inset + ob.EPS]
        xs, ys = zip((0.0, 0.0), *turn_points(legs, span), (span, sum(legs)))
        track = ob.reliable(ts, 100 * 2 ** (np.interp(ts, xs, ys) / 12))
        turns = ob.estimate(track, inset - ob.STEP, span, span, 100.0)[1][0]
        return tuple(np.diff(turns).round(2).tolist())
    expect("turn: a held dip is read in full wherever the frames fall",
           {legs_read((-1.2, 2.2), 0.1, phase, inset) for phase in np.arange(20) / 2000 for inset in (0.0, PHONE_RES)},
           {(-1.2, 2.2)})
    expect("turn: enough frames keep the straight legs", turn_points((2.1, -13.7), 0.169),
           [(0.169 * turn_fraction(2.1, 13.7, 0.169), 2.1)])
    held = [t for t, _ in turn_points((-1.2, 2.2), 0.09)]
    expect("turn: a shortage comes out of all the holds alike",
           np.diff([0.0, *held, 0.09]).round(6).tolist(),
           [0.021875, 0.007059, 0.02625, 0.012941, 0.021875])
    expect("turn: too short to hold keeps straight legs", len(turn_points((-1.2, 2.2), 0.07)), 1)
    bana = [("b", 0.0, 0.1), ("ɐ", 0.1, 0.2), ("n", 0.2, 0.3), ("æ", 0.3, 0.5)]
    split_word = dict(words=[dict(word="bana", start=0.0, end=0.5, vowels=[bana[1], bana[3]])])
    segs, dtargets = durations(split_word, split_word, parse("#2:1.5", 1))
    expect("durations: #2 stretches syllable 2 alone", [tuple(round(x, 6) for x in s) for s in segs],
           [(0.0, 0.2, 1.0), (0.2, 0.5, 1.5)])
    expect("durations: the word grows by the syllable's share", round(dtargets[0][0], 6), 0.65)
    rec = parselmouth.Sound(np.zeros(1000), 1000.0)
    t, v = pitch_values(rec, [(0.3, 2.0), (0.5, 4.0)])
    expect("pitch: held before the first target", float(v[t < 0.3].max()), 2.0)
    expect("pitch: straight between targets", round(float(v[np.isclose(t, 0.4)][0]), 6), 3.0)
    dp = duration_points(rec, [(0.2, 0.4, 2.0)])
    expect("warp: a stretched span", round(warp(dp, 0.4) - warp(dp, 0.2), 3), 0.4)
    expect("warp: a gap unchanged", round(warp(dp, 0.8) - warp(dp, 0.5), 4), 0.3)
    expect("warp: undone by unwarp", round(unwarp(dp, warp(dp, 0.35)), 6), 0.35)

    # 3. judging
    expect("judge: within tolerance", judge(2.0, 2.5, 0.2, 1.0), "pass")
    expect("judge: wrong sign, error within tolerance", judge(0.5, -0.4, 0.1, 1.0), "fail")
    expect("judge: sign within sensitivity", judge(2.0, -0.1, 0.2, 1.0), "undecided")
    expect("judge: target below sensitivity", judge(0.3, 0.3, 0.5, 1.0), "undecided")
    expect("judge: met only within sensitivity", judge(2.0, 2.95, 0.1, 1.0), "undecided")
    expect("judge: missed beyond sensitivity", judge(2.0, 3.2, 0.1, 1.0), "fail")
    expect("judge: no sensitivity", judge(2.0, 2.0, None, 1.0), "undecided")
    expect("judge: zero target within tolerance", judge(0.0, 0.4, 0.1, 1.0), "pass")
    expect("judge: measured exactly zero", judge(0.5, 0.0, 0.0, 1.0), "undecided")
    expect("judge: sign within sensitivity, error small", judge(0.5, 0.05, 0.1, 1.0), "undecided")
    expect("cuts: a verdict they disagree on is undecided",
           merge([("w", "level", 1.0, 1.1, "pass")], [("w", "level", 1.0, 2.5, "fail")])[0][4],
           "undecided (alignments: pass / fail)")
    expect("cuts: a verdict they agree on stands",
           merge([("w", "level", 1.0, 1.1, "pass")], [("w", "level", 1.0, 1.3, "pass")])[0][4], "pass")
    passed = ("go", "level", 1.0, 1.1, "pass")
    failed = ("go", "level", 1.0, 2.5, "fail")
    repeated = merge([passed, passed], [failed, passed])
    expect("cuts: only the first go is disputed", [r[4] for r in merge(repeated, [passed, passed])],
           ["undecided (alignments: pass / fail)", "pass"])
    for other in ([], [("go", "duration", 1.0, 1.1, "pass")]):
        try:
            merge([passed], other)
        except ValueError:
            continue
        expect("cuts: mismatched targets refused", other, "refused")
    one = dict(estimates=[(0.0, ((0.0, 0.5), 0.5, 0.0))] + [(None, None)] * 5)
    expect("^0: a single estimate is undecided", movement_verdicts((0.0,), one, None, None)[0][3], "undecided")
    two = dict(estimates=[(0.0, ((0.0, 0.5), 0.5, 0.0)), (0.0, ((0.0, -0.6), 0.0, -0.6))])
    expect("^0: unresolved is undecided", movement_verdicts((0.0,), two, None, "movement unresolved")[0][3],
           "undecided")
    split = dict(estimates=[(0.0, ((0.0, 3.0, -10.0), 3.0, -10.0))] * 3 + [(0.0, ((0.0, -9.0), 0.0, -9.0))] * 3)
    expect("a straight fall against a disputed turn is undecided",
           movement_verdicts((-9.0,), split, ("net", (-9.5, 0.5)), "turn unresolved")[0][3], "undecided")
    disputed = movement_verdicts((3.0, -13.0), split, ("net", (-9.5, 0.5)), "turn unresolved")
    expect("a disputed turn gives no individual leg measurements", [r[2:] for r in disputed],
           [("turn unresolved", "undecided")] * 2)
    expect("^0: within tolerance passes", movement_verdicts((0.0,), two, ("net", (0.0, 0.5)), None)[0][3], "pass")

    # timing: what is inferred, what is heard
    expect("edges: shared ones range between the cores, a last one at its core is open",
           edge_bounds([("a", 0.1, 0.475), ("b", 0.475, 0.8), ("c", 1.0, 1.3)],
                       [("a", 0.2, 0.35), ("b", 0.6, 0.7), ("c", 1.05, 1.3)]),
           [[(0.1, 0.1), (0.35, 0.6)], [(0.35, 0.6), (0.8, 0.8)], [(1.0, 1.0), (1.3, np.inf)]])
    expect("alignment: inferred edges compared by one rule",
           [edge_verdict((0.70, 1.00), f)[1] for f in ((0.72, 1.02), (0.80, 1.05))], ["pass", "fail"])
    expect("alignment: 30 ms inclusive",
           [edge_verdict((0.5, 0.5), (x, x))[1] for x in (0.53, 0.530001)], ["pass", "fail"])
    expect("duration: 15 ms inclusive", duration_verdict(0.1, 0.1, 0.115, 0.115, True), "pass")
    expect("duration: disputed edges cannot establish a miss",
           duration_verdict(0.30, 0.30, 0.35, 0.50, False), "undecided")
    expect("alignment: heard edges compared directly",
           [edge_verdict((0.50, 0.50), f)[1] for f in ((0.52, 0.52), (0.55, 0.55))], ["pass", "fail"])
    expect("alignment: an inferred edge against a heard one",
           [edge_verdict((0.70, 1.00), f)[1] for f in ((0.90, 0.90), (1.05, 1.05))], ["undecided", "fail"])
    expect("duration: every place of its edges within tolerance",
           duration_verdict(0.30, 0.30, 0.29, 0.31, True), "pass")
    expect("duration: some places within tolerance", duration_verdict(0.30, 0.30, 0.20, 0.40, True), "undecided")
    expect("duration: no place within tolerance", duration_verdict(0.30, 0.30, 0.35, 0.50, True), "fail")
    expect("duration: no pass on edges found elsewhere", duration_verdict(0.30, 0.30, 0.29, 0.31, False), "undecided")
    expect("duration: a plan that misses the target fails", duration_verdict(0.30, 0.45, 0.20, 0.50, True), "fail")
    expect("syllable: an edge inside the word is good to 15 ms at best",
           [tuple(round(x, 6) for x in b) for b in syllable_bounds(split_word["words"][0], 2, (0.0, 0.0), (0.5, 0.5))],
           [(0.185, 0.215), (0.5, 0.5)])
    expect("voicing: the edges of its stretches",
           [x.tolist() for x in voicing_edges(np.array([0.10, 0.11, 0.12, 0.30, 0.31]))], [[0.10, 0.30], [0.12, 0.31]])
    planned = (np.array([0.10, 0.30]), np.array([0.20, 0.40]))
    heard = lambda *starts: voicing_verdict(([0.30], [0.40]), planned, (np.array(starts), np.array([0.20, 0.41])))[1]
    expect("voicing: in place", heard(0.11, 0.32), "pass")
    expect("voicing: moved", heard(0.11, 0.38), "fail")
    expect("voicing: an edge that vanished has no time", heard(0.11), "undecided")
    expect("voicing: a word without edges", voicing_verdict(([], []), planned, planned), (None, "undecided"))
    expect("show: a 34 ms miss reads 34 ms", show([("the", "voicing edges", 0.0, 0.034, "fail")]).split()[-3:],
           ["34.0", "ms", "fail"])

    # 4. played on the eSpeak reading and checked
    text = "She ate the banana."
    snd, _ = ob.reference(text)
    key = ob.key_of(snd) * 2 ** (4 / 12)
    line = "+2 +4^3 . -2^4_3:1.3"
    out, targets = perform(snd, text, line, snd, key)
    import tempfile
    with tempfile.TemporaryDirectory(prefix="ekphon-perform-") as folder:
        path = os.path.join(folder, "played.wav")
        played = save_wav(out, path)
        expect("played: samples for checking match the WAV",
               bool(np.array_equal(played.values, parselmouth.Sound(path).values)), True)
    res = check(played, text, targets, key)
    print(show(res))
    again, _ = perform(snd, text, line, snd, key)
    expect("played: the same line gives the same sound", bool(np.array_equal(again.values, out.values)), True)
    verdict = {(w, q): v for w, q, _, _, v in res}
    expect("played: no target missed", [r[:2] for r in res if r[4] == "fail"], [])
    for q in (("ate", "level (direction)"), ("ate", "movement leg 1"), ("banana.", "level (direction)"),
              ("banana.", "movement leg 1"), ("banana.", "movement leg 2"), ("banana.", "duration"),
              ("banana.", "voicing edges"),
              ("banana.", "alignment"), ("She", "level (direction)")):
        expect(f"played: {q[0]} {q[1]} passes", verdict.get(q), "pass")
    def against(word, quantity, **changes):        # the verdict on this output against altered targets
        wrong = [dict(t, **changes) if t["word"] == word else t for t in targets]
        return [v for w, q, _, _, v in check(out, text, wrong, key) if (w, q) == (word, quantity)]
    expect("check catches a level of the wrong sign", against("ate", "level (direction)", level=-4.0), ["fail"])
    expect("check catches a misplaced word",
           against("ate", "alignment", start=tuple(x + 0.1 for x in targets[1]["start"])), ["fail"])
    expect("check catches a plan of the wrong duration", against("ate", "duration", duration=targets[1]["duration"] * 1.5),
           ["fail"])
    longer = targets[3]["duration"] * 1.5          # the plan agrees, so only the measured range can fail it
    expect("check catches a wrong duration in the sound", against("banana.", "duration", duration=longer, planned=longer),
           ["fail"])
    late = [[x + 0.06 for x in xs] for xs in targets[3]["voicing"]]
    expect("check catches voicing out of place", against("banana.", "voicing edges", voicing=late), ["fail"])
    expect("check catches the wrong shape", against("banana.", "movement leg 1", legs=(3.0,)), ["fail"])
    expect("check catches a movement where ^0 was asked", against("banana.", "movement", legs=(0.0,)), ["fail"])
    out2, targets2 = perform(snd, text, ". . . #2+0:1.5", snd, key)
    res2 = check(out2, text, targets2, key)
    print(show([r for r in res2 if r[0] == "banana."]))
    expect("syllable lengthening: syllable 2 passes",
           [v for w, q, _, _, v in res2 if q == "syllable 2 duration"], ["pass"])
    expect("syllable lengthening: the word lengthens by the syllable's share only",
           [v for w, q, _, _, v in res2 if (w, q) == ("banana.", "duration")], ["pass"])
    out3, targets3 = perform(snd, text, ". . . #1+4_6", snd, key)
    res3 = check(out3, text, targets3, key)
    print(show([r for r in res3 if r[0] == "banana."]))
    expect("#1: level measured on the chosen vowel passes",
           [v for w, q, _, _, v in res3 if (w, q) == ("banana.", "level (direction)")], ["pass"])
    print("selftest " + ("passed" if not failures else f"FAILED: {failures}"))
    return 1 if failures else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    if len(sys.argv) not in (6, 7):
        sys.exit(__doc__)
    text, carrier, reference, line, out_path = sys.argv[1:6]
    try:
        c = parselmouth.Sound(carrier).convert_to_mono()
        r = c if reference == carrier else parselmouth.Sound(reference).convert_to_mono()
        key = float(sys.argv[6]) if len(sys.argv) == 7 else ob.key_of(r)
        out, targets = perform(c, text, line, r, key)
        played = save_wav(out, out_path)
        print(show(check(played, text, targets, key)))
    except (ValueError, parselmouth.PraatError, OSError) as exc:
        sys.exit(f"perform.py: {exc}")
