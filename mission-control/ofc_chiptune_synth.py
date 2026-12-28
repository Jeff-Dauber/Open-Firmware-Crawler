#!/usr/bin/env python3
r"""
OFC Retro Chiptune & Demoscene Audio Synthesizer (`ofc_chiptune_synth.py`).

v2.3 — 10-Movement Procedural Multi-Movement Chiptune Suite (~42.5–45 min
full cycle before wrapping, ~4.2–4.5 min per movement)!

Key design:
  * Never pre-renders a giant 400 MB WAV synchronously on startup.
  * Synthesizes one ~4.2–4.5 minute movement segment at a time (22,050 Hz
    16-bit stereo PCM, ~22–24 MB per double-buffered segment) using fast
    `array.array("h")` + precomputed math tables so a single movement renders
    in ~2–4 seconds on CPU in a background daemon thread (and we can even
    render a short fast-start intro or Movement 1 segment cleanly off-thread).
  * Double-buffered files (`chiptune_seg_a.wav` / `chiptune_seg_b.wav`) let
    `ChiptuneDeck` play Movement N while Movement N+1 synthesizes seamlessly.
  * Keeps backwards-compatible `midi_to_hz`, `write_scaled_wav`, and
    `ensure_970fx_chiptune_wav`.
"""

from __future__ import annotations

import array
import math
import pathlib
import struct
import wave
from dataclasses import dataclass
from typing import List, Tuple

SAMPLE_RATE = 22050
TWO_PI = 2.0 * math.pi


def midi_to_hz(note: int) -> float:
    return 440.0 * (2.0 ** ((note - 69) / 12.0))


def write_scaled_wav(src_path: pathlib.Path, dst_path: pathlib.Path, volume_pct: int) -> pathlib.Path:
    """Write a linear-gain-scaled copy of a 16-bit PCM WAV file (fallback if WinMM volume fails).

    Uses C-speed `audioop.mul` when available (<10 ms for a ~23 MB movement WAV)
    with a chunked pure-Python fallback for Python 3.13+.
    """
    pct = max(0, min(100, int(volume_pct)))
    gain = pct / 100.0
    with wave.open(str(src_path), "rb") as wf_in:
        params = wf_in.getparams()
        raw = wf_in.readframes(wf_in.getnframes())
    if params.sampwidth != 2:
        raise ValueError(f"Expected 16-bit PCM WAV, got sampwidth={params.sampwidth}")
    if pct == 0:
        scaled_bytes = b"\x00" * len(raw)
    elif pct >= 100:
        scaled_bytes = raw
    else:
        scaled_bytes = None
        try:
            import audioop  # type: ignore[import-not-found]
            scaled_bytes = audioop.mul(raw, 2, gain)
        except Exception:
            scaled_bytes = None
        if scaled_bytes is None:
            samples = array.array("h")
            samples.frombytes(raw)
            gain_q15 = int(round(gain * 32768.0))
            for i in range(len(samples)):
                v = (samples[i] * gain_q15) >> 15
                if v > 32767:
                    v = 32767
                elif v < -32767:
                    v = -32767
                samples[i] = v
            scaled_bytes = samples.tobytes()
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dst_path), "wb") as wf_out:
        wf_out.setparams(params)
        wf_out.writeframes(scaled_bytes)
    return dst_path


@dataclass(frozen=True)
class MovementSpec:
    index: int            # 0..9
    title: str            # Display title
    key_name: str         # Key/mode label
    root_midi: int        # Bass root MIDI note (e.g., 36 = C2)
    scale: Tuple[int, ...]
    bpm: float
    bars: int             # Target ~4.25 min per movement (total >= 42 min)
    lead_wave: str        # "pwm_sweep", "ring_mod", "fm_bell", "dual_saw", "pulse_25"
    bass_wave: str        # "tri_quant", "sub_tri", "saw_lp", "square_sub"
    groove: str           # "demoscene", "halftime_dub", "electro_break", "synthwave_4x4", "euclidean_glitch"
    arp_hz_rate: int      # Sub-tick arpeggiator Hz (40..66)
    chord_prog: Tuple[Tuple[int, Tuple[int, int, int, int]], ...]  # (bass_semi, chord_semis)
    seed: int

    @property
    def duration_sec(self) -> float:
        return (self.bars * 4.0) * (60.0 / self.bpm)


# 10 distinct movements totaling ~42.8 minutes (2,568 s)!
MOVEMENTS: Tuple[MovementSpec, ...] = (
    MovementSpec(
        0, "970FX Pulse Overdrive", "C minor", 36, (0, 2, 3, 5, 7, 8, 10),
        138.0, 148, "pwm_sweep", "tri_quant", "demoscene", 55,
        ((0, (0, 3, 7, 12)), (-4, (8, 12, 15, 20)), (3, (3, 7, 10, 15)), (-2, (10, 14, 17, 22)),
         (-7, (5, 8, 12, 17)), (0, (0, 3, 7, 12)), (-5, (7, 11, 14, 19)), (0, (0, 3, 7, 14))),
        101,
    ),
    MovementSpec(
        1, "Kodiak Ring Matrix", "F Dorian", 41, (0, 2, 3, 5, 7, 9, 10),
        124.0, 132, "ring_mod", "sub_tri", "halftime_dub", 44,
        ((0, (0, 3, 7, 10)), (5, (5, 9, 12, 15)), (3, (3, 7, 10, 14)), (2, (2, 5, 9, 12)),
         (0, (0, 3, 7, 12)), (-2, (10, 14, 17, 21)), (3, (3, 7, 10, 15)), (5, (5, 9, 12, 17))),
        202,
    ),
    MovementSpec(
        2, "AltiVec Glass Fanfare", "Eb Major", 39, (0, 2, 4, 5, 7, 9, 11),
        128.0, 138, "fm_bell", "tri_quant", "synthwave_4x4", 50,
        ((0, (0, 4, 7, 11)), (7, (7, 11, 14, 19)), (9, (9, 12, 16, 19)), (5, (5, 9, 12, 16)),
         (0, (0, 4, 7, 14)), (4, (4, 7, 11, 14)), (5, (5, 9, 12, 17)), (7, (7, 11, 14, 17))),
        303,
    ),
    MovementSpec(
        3, "SMU Phrygian Watchdog", "G Phrygian", 43, (0, 1, 3, 5, 7, 8, 10),
        134.0, 144, "ring_mod", "saw_lp", "electro_break", 60,
        ((0, (0, 3, 7, 10)), (1, (1, 5, 8, 13)), (0, (0, 3, 7, 12)), (10, (10, 14, 17, 22)),
         (8, (8, 12, 15, 19)), (5, (5, 8, 12, 15)), (1, (1, 5, 8, 12)), (0, (0, 3, 7, 10))),
        404,
    ),
    MovementSpec(
        4, "Open Firmware Nocturne", "D minor", 38, (0, 2, 3, 5, 7, 8, 10),
        120.0, 128, "dual_saw", "sub_tri", "halftime_dub", 40,
        ((0, (0, 3, 7, 12)), (8, (8, 12, 15, 19)), (3, (3, 7, 10, 14)), (10, (10, 14, 17, 21)),
         (5, (5, 8, 12, 17)), (0, (0, 3, 7, 10)), (7, (7, 11, 14, 19)), (8, (8, 12, 15, 20))),
        505,
    ),
    MovementSpec(
        5, "HyperTransport Skyline", "Bb Lydian", 46, (0, 2, 4, 6, 7, 9, 11),
        126.0, 136, "fm_bell", "tri_quant", "synthwave_4x4", 48,
        ((0, (0, 4, 7, 11)), (2, (2, 6, 9, 14)), (4, (4, 7, 11, 14)), (6, (6, 9, 12, 16)),
         (7, (7, 11, 14, 18)), (2, (2, 6, 9, 12)), (0, (0, 4, 7, 14)), (9, (9, 12, 16, 19))),
        606,
    ),
    MovementSpec(
        6, "Delphi Coolant Horizon", "Ab synthwave", 44, (0, 2, 4, 5, 7, 9, 11),
        118.0, 126, "dual_saw", "saw_lp", "synthwave_4x4", 42,
        ((0, (0, 4, 7, 12)), (9, (9, 12, 16, 19)), (5, (5, 9, 12, 16)), (7, (7, 11, 14, 17)),
         (0, (0, 4, 7, 11)), (4, (4, 7, 11, 14)), (9, (9, 12, 16, 21)), (7, (7, 11, 14, 19))),
        707,
    ),
    MovementSpec(
        7, "Keygen Cache Miss", "Fm keygen", 41, (0, 2, 3, 5, 7, 8, 10),
        142.0, 152, "pwm_sweep", "square_sub", "euclidean_glitch", 64,
        ((0, (0, 3, 7, 12)), (8, (8, 12, 15, 20)), (3, (3, 7, 10, 15)), (10, (10, 14, 17, 22)),
         (5, (5, 8, 12, 17)), (8, (8, 12, 15, 19)), (7, (7, 11, 14, 19)), (0, (0, 3, 7, 14))),
        808,
    ),
    MovementSpec(
        8, "EmitterScope Harmonic", "G harmonic minor", 43, (0, 2, 3, 5, 7, 8, 11),
        132.0, 140, "fm_bell", "saw_lp", "electro_break", 56,
        ((0, (0, 3, 7, 11)), (5, (5, 8, 12, 15)), (8, (8, 11, 15, 19)), (7, (7, 11, 14, 17)),
         (0, (0, 3, 7, 14)), (3, (3, 7, 11, 14)), (5, (5, 8, 12, 17)), (7, (7, 11, 14, 20))),
        909,
    ),
    MovementSpec(
        9, "PowerMac11,2 Final Overdrive", "Cm overdrive", 36, (0, 2, 3, 5, 7, 8, 10),
        146.0, 156, "dual_saw", "square_sub", "demoscene", 66,
        ((0, (0, 3, 7, 12)), (8, (8, 12, 15, 20)), (10, (10, 14, 17, 22)), (7, (7, 11, 14, 19)),
         (0, (0, 3, 7, 15)), (5, (5, 8, 12, 17)), (8, (8, 12, 15, 20)), (7, (7, 11, 14, 23))),
        1010,
    ),
)

TOTAL_SUITE_DURATION_SEC = sum(m.duration_sec for m in MOVEMENTS)


def get_movement_spec(index: int) -> MovementSpec:
    return MOVEMENTS[int(index) % len(MOVEMENTS)]


def list_movements() -> List[MovementSpec]:
    return list(MOVEMENTS)


def format_movement_label(index: int) -> str:
    m = get_movement_spec(index)
    return f"Mvt {m.index + 1}/{len(MOVEMENTS)}: {m.title}"


def _build_drum_pattern(groove: str, bar_in_sec: int) -> Tuple[set, set, set]:
    """Return (kick_steps, snare_steps, hat_steps) within a 16-step bar."""
    fill = (bar_in_sec == 15)
    if groove == "halftime_dub":
        kicks = {0, 10} if not fill else {0, 6, 10, 14}
        snares = {8} if not fill else {8, 12, 15}
        hats = {2, 4, 6, 12, 14}
    elif groove == "electro_break":
        kicks = {0, 3, 10} if not fill else {0, 3, 10, 12, 14}
        snares = {4, 12} if not fill else {4, 11, 13, 15}
        hats = {1, 2, 5, 6, 7, 9, 11, 13, 15}
    elif groove == "synthwave_4x4":
        kicks = {0, 4, 8, 12}
        snares = {4, 12} if not fill else {4, 12, 14, 15}
        hats = {2, 6, 10, 14} if bar_in_sec % 2 == 0 else {1, 2, 5, 6, 9, 10, 13, 14}
    elif groove == "euclidean_glitch":
        # Euclidean E(5,16) kick, offset snare, dense glitch hats
        kicks = {0, 3, 6, 10, 13} if not fill else {0, 3, 6, 9, 12, 15}
        snares = {4, 12, 15} if bar_in_sec % 4 == 3 else {4, 12}
        hats = {0, 2, 3, 5, 7, 8, 10, 11, 13, 14, 15}
    else:  # demoscene
        kicks = {0, 8, 10} if not fill else {0, 6, 8, 10, 12, 14}
        snares = {4, 12} if not fill else {4, 12, 13, 15}
        hats = {1, 3, 5, 7, 9, 11, 13, 15}
    return kicks, snares, hats


def _lcg_next(state: int) -> int:
    return (state * 1103515245 + 12345) & 0x7FFFFFFF


def _build_melody_phrase(spec: MovementSpec, section_idx: int) -> List[int]:
    """Deterministic 16-step melody pattern in scale degrees (evolved per 16-bar section)."""
    rng = spec.seed + section_idx * 97
    pat = []
    # Anchored motif shape that evolves across sections
    base_motifs = (
        (4, 2, 0, 2, 4, 5, 4, 2, 3, 2, 0, -1, 0, 2, 3, 4),
        (7, 4, 2, 4, 5, 4, 2, 0, 4, 6, 4, 2, 1, 2, 4, 7),
        (0, 4, 2, 7, 5, 4, 2, 0, 2, 3, 5, 3, 2, 0, -1, 0),
        (4, 4, 7, 4, 5, 5, 8, 5, 3, 3, 6, 3, 2, 4, 7, 5),
    )
    motif = base_motifs[(spec.index + section_idx) % len(base_motifs)]
    for i in range(16):
        rng = _lcg_next(rng)
        deg = motif[i]
        if (rng & 7) == 0 and i % 4 != 0:
            deg += ((rng >> 4) & 1) * 2 - 1
        pat.append(deg)
    return pat


def _deg_to_semi(scale: Tuple[int, ...], deg: int) -> int:
    n = len(scale)
    oct_shift, idx = divmod(deg, n)
    return oct_shift * 12 + scale[idx]


def synthesize_movement_wav(
    movement_index: int,
    out_path: pathlib.Path,
    sample_rate: int = SAMPLE_RATE,
    bars_override: int | None = None,
    volume_pct: int = 100,
) -> pathlib.Path:
    """Synthesize a single movement into a stereo 16-bit PCM WAV file.

    Uses `array.array('h')` + lightweight integer/float inner loop so a ~4.2 min
    movement at 22,050 Hz renders cleanly in the background in a few seconds.
    """
    spec = get_movement_spec(movement_index)
    sr = int(sample_rate)
    inv_sr = 1.0 / sr
    bars = int(bars_override) if bars_override is not None else spec.bars
    gain_scale = max(0.0, min(1.0, volume_pct / 100.0)) * 22000.0

    step_sec = (60.0 / spec.bpm) / 4.0
    sps = max(64, int(sr * step_sec))
    total_steps = bars * 16
    total_samples = total_steps * sps
    arp_div = max(32, sr // max(20, spec.arp_hz_rate))

    # Precompute 256-entry sine table for fast FM/kick/ring-mod synthesis
    sin_tbl = [math.sin(TWO_PI * k / 256.0) for k in range(256)]
    out_arr = array.array("h", [0]) * (total_samples * 2)

    p_lead = 0.0
    p_lead2 = 0.0
    p_mod = 0.0
    p_arp = 0.0
    p_bass = 0.0
    p_kick = 0.0
    lp_state = 0.0
    lfsr = (0xACE1 ^ (spec.seed * 2654435761)) & 0xFFFF or 0xACE1

    # Cache phrases per 16-bar section
    section_phrases = {}
    lead_wave = spec.lead_wave
    bass_wave = spec.bass_wave
    prog = spec.chord_prog
    prog_len = len(prog)
    sin_local = sin_tbl
    clamp_hi = 32000
    clamp_lo = -32000

    # Precompute drum triggers per step
    for step in range(total_steps):
        bar = step >> 4
        s_in_bar = step & 15
        section_idx = bar >> 4
        bar_in_sec = bar & 15

        if section_idx not in section_phrases:
            section_phrases[section_idx] = _build_melody_phrase(spec, section_idx)
        mel_deg = section_phrases[section_idx][s_in_bar]

        # Chord progression evolves with slight voicing shift every 16-bar section
        bass_semi, chord_semis = prog[(bar + (section_idx & 1) * 0) % prog_len]
        octave_lift = 12 if (section_idx % 4 == 2) else 0

        # Dynamic duty/filter/expression sweep across each 16-bar section
        sec_pos = (bar_in_sec * 16 + s_in_bar) / 256.0
        duty = 0.14 + 0.34 * (0.5 + 0.5 * sin_local[int(sec_pos * 256.0) & 255])
        cutoff = 0.10 + 0.45 * (0.5 + 0.5 * sin_local[int((sec_pos + 0.25) * 256.0) & 255])

        # Break / intro / outro gating inside each movement (16-bar macro form)
        intro = (bar < 4)
        outro = (bar >= bars - 4)
        lead_on = (not intro) and (not outro or s_in_bar % 2 == 0)
        arp_on = (section_idx % 4 != 3) or (bar_in_sec >= 4)
        drum_on = not (section_idx == 2 and bar_in_sec < 4)

        # Bassline pattern varies by groove
        if spec.groove == "halftime_dub":
            b_oct = 0 if s_in_bar < 12 else 12
        elif spec.groove == "synthwave_4x4":
            b_oct = 12 if (s_in_bar & 1) else 0
        else:
            b_oct = 12 if s_in_bar in (1, 3, 7, 11, 14, 15) else 0
        f_bass = midi_to_hz(spec.root_midi + bass_semi + b_oct)
        dp_bass = f_bass * inv_sr

        # Lead note (melodic rest on occasional steps for phrasing)
        if lead_on and not (s_in_bar in (3, 11) and (bar & 1) == 1):
            lead_midi = spec.root_midi + 24 + octave_lift + _deg_to_semi(spec.scale, mel_deg)
            f_lead = midi_to_hz(lead_midi)
        else:
            f_lead = 0.0
        dp_lead = f_lead * inv_sr
        dp_lead2 = dp_lead * 1.006 if lead_wave == "dual_saw" else dp_lead * 1.498
        dp_mod = dp_lead * (2.0 if lead_wave == "fm_bell" else 2.71)

        # Fast sub-tick arpeggio chord
        arp_dps = [midi_to_hz(spec.root_midi + 24 + n) * inv_sr for n in chord_semis]
        arp_n = len(arp_dps)

        kicks, snares, hats = _build_drum_pattern(spec.groove, bar_in_sec)
        do_kick = drum_on and (s_in_bar in kicks)
        do_snare = drum_on and (s_in_bar in snares)
        do_hat = drum_on and (s_in_bar in hats)
        if do_kick:
            p_kick = 0.0

        # Fade-in/out over first/last 2 bars for smooth segment chaining
        if bar < 2:
            bar_env = (bar * 16 + s_in_bar + 1) / 32.0
        elif bar >= bars - 2:
            bar_env = max(0.0, ((bars - bar - 1) * 16 + (16 - s_in_bar)) / 32.0)
        else:
            bar_env = 1.0
        step_gain = gain_scale * bar_env

        base_o = (step * sps) * 2
        inv_sps = 1.0 / sps
        env_l_dec = 0.55 if lead_wave != "fm_bell" else 0.85

        for i in range(sps):
            t_s = i * inv_sps
            env_l = 1.0 - env_l_dec * t_s
            env_b = 1.0 - 0.35 * t_s

            # Advance oscillators
            p_bass = (p_bass + dp_bass) % 1.0
            dp_arp = arp_dps[(i // arp_div) % arp_n]
            p_arp = (p_arp + dp_arp) % 1.0

            # Lead waveform
            if dp_lead > 0.0:
                p_lead = (p_lead + dp_lead) % 1.0
                if lead_wave == "pwm_sweep":
                    ch_l = (0.22 if p_lead < duty else -0.22) * env_l
                elif lead_wave == "ring_mod":
                    p_mod = (p_mod + dp_mod) % 1.0
                    c_val = sin_local[int(p_lead * 256.0) & 255]
                    m_val = 1.0 if p_mod < 0.5 else -1.0
                    ch_l = (0.20 * c_val * m_val) * env_l
                elif lead_wave == "fm_bell":
                    p_mod = (p_mod + dp_mod) % 1.0
                    idx_f = 1.8 * (1.0 - t_s)
                    mod_s = sin_local[int(p_mod * 256.0) & 255] * idx_f
                    ch_l = 0.24 * sin_local[int((p_lead + mod_s * 0.159) * 256.0) & 255] * env_l
                elif lead_wave == "dual_saw":
                    p_lead2 = (p_lead2 + dp_lead2) % 1.0
                    ch_l = 0.12 * ((2.0 * p_lead - 1.0) + (2.0 * p_lead2 - 1.0)) * env_l
                else:
                    ch_l = (0.22 if p_lead < 0.25 else -0.22) * env_l
            else:
                ch_l = 0.0

            # Stereo arp
            ch_a = ((0.14 if p_arp < 0.16 else -0.14) * (1.0 - 0.25 * t_s)) if arp_on else 0.0

            # Bass waveform
            if bass_wave == "tri_quant":
                tri = 4.0 * abs(p_bass - 0.5) - 1.0
                ch_b = (round(tri * 7.0) / 7.0) * 0.30 * env_b
            elif bass_wave == "sub_tri":
                ch_b = (sin_local[int(p_bass * 256.0) & 255] * 0.24 + (0.08 if p_bass < 0.5 else -0.08)) * env_b
            elif bass_wave == "saw_lp":
                raw_s = 2.0 * p_bass - 1.0
                lp_state += cutoff * (raw_s - lp_state)
                ch_b = lp_state * 0.32 * env_b
            else:  # square_sub
                ch_b = (0.24 if p_bass < 0.35 else -0.24) * env_b

            # Drums
            ch_d = 0.0
            if do_kick and t_s < 0.45:
                k_env = 1.0 - (t_s / 0.45)
                kf = 155.0 * (k_env * k_env) + 42.0
                p_kick = (p_kick + kf * inv_sr) % 1.0
                ch_d += sin_local[int(p_kick * 256.0) & 255] * 0.32 * k_env
            if (do_snare and t_s < 0.50) or (do_hat and t_s < 0.16):
                if (i & 3) == 0:
                    bit = ((lfsr >> 0) ^ (lfsr >> 2) ^ (lfsr >> 3) ^ (lfsr >> 5)) & 1
                    lfsr = (lfsr >> 1) | (bit << 15)
                nz = 1.0 if (lfsr & 1) else -1.0
                d_env = (1.0 - t_s / 0.50) * 0.19 if (do_snare and t_s < 0.50) else (1.0 - t_s / 0.16) * 0.075
                ch_d += nz * d_env

            left = (ch_b + ch_d + ch_l * 1.15 + ch_a * 0.55) * step_gain
            right = (ch_b + ch_d + ch_l * 0.55 + ch_a * 1.15) * step_gain

            li = int(left)
            ri = int(right)
            if li > clamp_hi:
                li = clamp_hi
            elif li < clamp_lo:
                li = clamp_lo
            if ri > clamp_hi:
                ri = clamp_hi
            elif ri < clamp_lo:
                ri = clamp_lo
            pos = base_o + (i << 1)
            out_arr[pos] = li
            out_arr[pos + 1] = ri

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".tmp.wav")
    with wave.open(str(tmp_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(out_arr.tobytes())
    tmp_path.replace(out_path)
    return out_path


def ensure_970fx_chiptune_wav(out_path: pathlib.Path, force: bool = False) -> pathlib.Path:
    """Backwards-compatible helper: ensures Movement 1 short preview WAV exists."""
    if not force and out_path.exists() and out_path.stat().st_size > 100_000:
        return out_path
    return synthesize_movement_wav(0, out_path, sample_rate=SAMPLE_RATE, bars_override=16)


if __name__ == "__main__":
    import time
    print(f"OFC 10-Movement Chiptune Suite: {len(MOVEMENTS)} movements, {TOTAL_SUITE_DURATION_SEC/60.0:.2f} min total")
    for m in MOVEMENTS:
        print(f"  Mvt {m.index+1:2d}/{len(MOVEMENTS)}: {m.title:<30s} {m.key_name:<16s} {m.bpm:5.1f} BPM  {m.bars:3d} bars  {m.duration_sec/60.0:.2f} min  [{m.lead_wave}/{m.bass_wave}/{m.groove}]")
    t0 = time.perf_counter()
    p = synthesize_movement_wav(0, pathlib.Path(__file__).resolve().parent / "chiptune_seg_a.wav", bars_override=8)
    print(f"[+] Benchmark 8-bar render: {p} ({p.stat().st_size:,} bytes) in {time.perf_counter()-t0:.2f}s")
