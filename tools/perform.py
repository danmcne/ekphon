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
             carrier. ^r_f, _f^r: the turn divides that time in proportion to the legs, so both move at one rate.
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
shape; ^0 needs every estimate's excursion within 1.5 st. Durations: within 10% or 15 ms, whichever is larger,
against the target in seconds (no tempo renormalisation). Alignment: the output's aligned word edges within 30 ms of
the carrier's edges mapped through P1's own duration tier.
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


def analyse(snd, text):
    """The recording cut to its speech (time from 0), its words with phones, and its reliable F0 (autocorrelation)."""
    rec = ob.speech_part(snd)
    rec = call(rec, "Extract part", rec.xmin, rec.xmax, "rectangular", 1.0, "no")
    words, phones = ob.align(rec, text)
    ipa = ob.espeak_words(text)
    if len(ipa) != len(words):
        raise ValueError(f"espeak-ng gives {len(ipa)} words for {len(words)}")
    return dict(rec=rec, words=word_info(words, phones, ipa), phones=phones, track=ob.tracks(rec)[0])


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


def points(car, slots):
    """Pitch targets (carrier time, semitones from the key), in time order."""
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
                tm = tc + (te - tc) * abs(e["move"][0]) / (abs(e["move"][0]) + abs(e["move"][1]))
                pts += [(tm, lv + e["move"][0]), (te, lv + sum(e["move"]))]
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


def perform(carrier_snd, text, line, reference_snd, key_hz, seed=1):
    """(output sound, targets) for one notation line played on the carrier. Praat's overlap-add draws random
    periods in voiceless stretches; the seed makes the output repeatable, so the clip checked is the clip heard."""
    car = analyse(carrier_snd, text)
    ref = car if reference_snd is carrier_snd else analyse(reference_snd, text)
    slots = parse(line, len(car["words"]))
    pts = points(car, slots)
    segs, dtargets = durations(car, ref, slots)
    dpts = duration_points(car["rec"], segs)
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
    targets = []
    for w, e, (d, syl) in zip(car["words"], slots, dtargets):
        lv, source = level_of(e)
        targets.append(dict(word=w["word"], level=lv, source=source, legs=e["move"], duration=d, syl=e["syl"],
                            start=warp(dpts, w["start"]), end=warp(dpts, w["end"]),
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


def verdicts(out, text, targets, key_hz, variant):
    rows = ob.measure(out, text, key_hz, [t["syl"] for t in targets], variant)
    lead, tail, flip = ob.VARIANTS[variant]
    words, phones = ob.align(ob.speech_part(out, lead, tail), text, flip)
    info = word_info(words, phones, ob.espeak_words(text))
    res = []
    for t, row, w in zip(targets, rows, info, strict=True):
        level, move, note = ob.summarize(row)
        res.append((w["word"], f"level ({t['source']})", t["level"], level[0] if level else None,
                    judge(t["level"], *(level or (None, None)), LEVEL_TOL)))
        if t["legs"] is not None:
            res += [(w["word"],) + v for v in movement_verdicts(t["legs"], row, move, note)]
        d = w["end"] - w["start"]
        res.append((w["word"], "duration", t["duration"], d,
                    "pass" if abs(d - t["duration"]) <= max(DUR_REL * t["duration"], DUR_ABS) else "fail"))
        off = max(abs(w["start"] - t["start"]), abs(w["end"] - t["end"]))
        res.append((w["word"], "alignment", 0.0, off, "pass" if off <= ALIGN_TOL else "fail"))
        if t["syllable"] is not None:
            s, e = syllable(w, t["syllable"][0])
            target = t["syllable"][1]
            res.append((w["word"], f"syllable {t['syllable'][0]} duration", target, e - s,
                        "pass" if abs(e - s - target) <= max(DUR_REL * target, DUR_ABS) else "fail"))
    return res


def show(res):
    fmt = lambda v: "-" if v is None else (f"{v:+.2f}" if isinstance(v, float) else str(v))
    return "\n".join(f"  {w:<10} {q:<24} target {fmt(t):<16} measured {fmt(m):<10} {v}" for w, q, t, m, v in res)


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
    expect("points: anchors at the onset windows, turn at one rate, end at the last voiced frame",
           [(round(t, 6), v) for t, v in points(fake, parse(". +1^3_2", 2))],
           [(0.11, 0.0), (0.51, 1.0), (0.804, 4.0), (1.0, 2.0)])
    rec = parselmouth.Sound(np.zeros(1000), 1000.0)
    t, v = pitch_values(rec, [(0.3, 2.0), (0.5, 4.0)])
    expect("pitch: held before the first target", float(v[t < 0.3].max()), 2.0)
    expect("pitch: straight between targets", round(float(v[np.isclose(t, 0.4)][0]), 6), 3.0)
    dp = duration_points(rec, [(0.2, 0.4, 2.0)])
    expect("warp: a stretched span", round(warp(dp, 0.4) - warp(dp, 0.2), 3), 0.4)
    expect("warp: a gap unchanged", round(warp(dp, 0.8) - warp(dp, 0.5), 4), 0.3)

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
              ("banana.", "alignment"), ("She", "level (direction)")):
        expect(f"played: {q[0]} {q[1]} passes", verdict.get(q), "pass")
    def against(word, quantity, **changes):        # the verdict on this output against altered targets
        wrong = [dict(t, **changes) if t["word"] == word else t for t in targets]
        return [v for w, q, _, _, v in check(out, text, wrong, key) if (w, q) == (word, quantity)]
    expect("check catches a level of the wrong sign", against("ate", "level (direction)", level=-4.0), ["fail"])
    expect("check catches a misplaced word", against("ate", "alignment", start=targets[1]["start"] + 0.1), ["fail"])
    expect("check catches a wrong duration", against("ate", "duration", duration=targets[1]["duration"] * 1.5),
           ["fail"])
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
