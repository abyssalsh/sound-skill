#!/usr/bin/env python3
"""Search local Apple sound effects and place cues on a video timeline."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import wave

try:
    import numpy as np
except ImportError:
    np = None

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPLE_ASSETS_DIR = os.path.join(SKILL_DIR, "assets", "apple")
CATALOG_PATH = os.path.join(SKILL_DIR, "assets", "apple_catalog.json")

PRESETS = (
    "error_thump", "stop_sub_thud", "msg_send", "msg_reply", "pipeline_steps",
    "stamp_deliver", "crown_sweep", "celebrate_unlock", "box_pop", "triple_like",
    "mouse_click_glow", "ai_wake", "ai_confirm", "screenshot_shutter",
    "trash_crumple", "poof_vanish", "plugin_mount", "pen_stroke", "key_tap",
)

# C-major pentatonic pitch ratios (C, D, E, G, A, C2)
PENTATONIC = [1.000, 1.12246, 1.25992, 1.49831, 1.68179, 2.000]

# Short convenient aliases -> catalog IDs (all 83 catalog IDs also work directly!)
ALIASES = {
    "funk": "sounds_funk",
    "tink": "sounds_tink",
    "pop": "sounds_pop",
    "glass": "sounds_glass",
    "basso": "sounds_basso",
    "hero": "sounds_hero",
    "ping": "sounds_ping",
    "bottle": "sounds_bottle",
    "blow": "sounds_blow",
    "frog": "sounds_frog",
    "morse": "sounds_morse",
    "purr": "sounds_purr",
    "sosumi": "sounds_sosumi",
    "submarine": "sounds_submarine",
    "sent": "system_sentmessage",
    "ack": "system_acknowledgment_sent",
    "pay": "system_payment_success",
    "pay_fail": "system_payment_failure",
    "mkey": "system_media_keys",
    "shutter": "system_screen_capture",
    "mount": "system_volume_mount",
    "unmount": "system_volume_unmount",
    "handoff": "system_media_handoff",
    "rec_start": "system_begin_record",
    "rec_end": "system_end_record",
    "ai_wake": "siri_jbl_begin_short",
    "ai_wake_long": "siri_jbl_begin",
    "ai_confirm": "siri_jbl_confirm",
    "ai_cancel": "siri_jbl_cancel",
    "trash": "finder_move_to_trash",
    "empty_trash": "finder_empty_trash",
    "poof": "dock_poof_item_off_dock",
    "pen1": "ink_inksoundstroke1",
    "pen2": "ink_inksoundstroke2",
    "pen3": "ink_inksoundstroke3",
    "pen4": "ink_inksoundstroke4",
    "join": "facetime_multiway_join",
    "leave": "facetime_multiway_leave",
    "key_tap": "accessibility_slow_keys_key_registered",
    "toggle_on": "accessibility_sticky_keys_on",
    "toggle_off": "accessibility_sticky_keys_off",
}

_CATALOG_CACHE = None


def load_catalog():
    global _CATALOG_CACHE
    if _CATALOG_CACHE is None:
        with open(CATALOG_PATH, encoding="utf-8") as catalog:
            _CATALOG_CACHE = json.load(catalog)["items"]
    return _CATALOG_CACHE


def catalog_path(item):
    """Find a sound in a local library or on the system volume."""
    external_root = os.environ.get("APPLE_SFX_ASSETS")
    roots = [Path(external_root)] if external_root else []
    roots.append(Path(APPLE_ASSETS_DIR))
    for root in roots:
        path = root / item["rel_path"]
        if path.is_file():
            return path.absolute()
    system_path = Path(item["system_path"])
    if system_path.is_file():
        return system_path
    return None


def find_sound(name_or_id):
    name = name_or_id.casefold()
    target = ALIASES.get(name, name)
    for item in load_catalog():
        if target in {item["id"], item["name"].casefold(), item["rel_path"].casefold()}:
            return item
    return None


def resolve_apple_sound(name_or_id):
    """Resolve an alias, catalog ID, or existing audio path."""
    path = Path(name_or_id)
    if path.is_file():
        return str(path)
    item = find_sound(str(name_or_id))
    if item:
        path = catalog_path(item)
        if path:
            return str(path)
    path = Path(APPLE_ASSETS_DIR) / name_or_id
    if path.is_file():
        return str(path)
    raise FileNotFoundError(f"Apple sound unavailable: {name_or_id}. Run inspect or use Freesound.")


@contextmanager
def decodable_path(path, item):
    """Convert indexed CAF sources whose portable local copy is WAV."""
    path = Path(path)
    if item and path.suffix.lower() == ".caf" and item["rel_path"].endswith(".wav"):
        with TemporaryDirectory(prefix="apple-sfx-") as temp:
            output = Path(temp) / "decoded.wav"
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", str(path), str(output)], check=True)
            yield output
    else:
        yield path


def require_numpy():
    if np is None:
        raise RuntimeError("Audio shaping and rendering require NumPy for this Python environment.")


def search_catalog(query="", category=None, max_seconds=None, limit=10):
    """Search the Apple sound catalog by Chinese and English keywords."""
    items = load_catalog()
    terms = [t.strip().lower() for t in query.replace("，", " ").replace(",", " ").split() if t.strip()]
    scored = []
    for it in items:
        if category and it["category"].lower() != category.lower():
            continue
        if max_seconds is not None and it["seconds"] > max_seconds:
            continue
        if not terms:
            scored.append((1, it))
            continue
        hay_id = (it["id"] + " " + it["name"] + " " + it["category"]).lower()
        hay_tags = " ".join(it.get("tags", [])).lower()
        score = 0
        for t in terms:
            if t in hay_tags:
                score += 3
            if t in hay_id:
                score += 2
        if score > 0:
            scored.append((score, it))
    scored.sort(key=lambda x: (-x[0], x[1]["seconds"], x[1]["id"]))
    return [it for _, it in scored[:limit]]


def load_shaped_clip(path, sr=48000, pitch=1.0, max_dur=None, lowpass=None, highpass=40, fade_out=0.025):
    """Load audio via ffmpeg with tape-style pitch shift, EQ polish, leading silence trim & cosine tail fade."""
    require_numpy()
    item = find_sound(str(path))
    if item is None:
        item = next((it for it in load_catalog() if it["system_path"] == str(path)), None)
    path = resolve_apple_sound(path)
    af = []
    if abs(pitch - 1.0) > 1e-4:
        target_sr = int(round(sr * pitch))
        af.extend([f"aresample={sr}", f"asetrate={target_sr}", f"aresample={sr}"])
    if highpass:
        af.append(f"highpass=f={highpass}")
    if lowpass:
        af.append(f"lowpass=f={lowpass}")
    with decodable_path(path, item) as source_path:
        cmd = ["ffmpeg", "-v", "error", "-i", str(source_path)]
        if max_dur is not None:
            cmd += ["-t", str(max_dur)]
        if af:
            cmd += ["-af", ",".join(af)]
        cmd += ["-f", "s16le", "-ac", "2", "-ar", str(sr), "-"]
        raw = subprocess.check_output(cmd)
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64).reshape(-1, 2) / 32768.0
    if len(arr) == 0:
        return arr
    mono = np.abs(arr).mean(axis=1)
    nz = np.where(mono > 1e-3)[0]
    if len(nz) > 0:
        start_i = max(0, nz[0] - int(0.003 * sr))
        arr = arr[start_i:]
    pk = np.max(np.abs(arr)) + 1e-9
    arr = (arr / pk) * 0.85
    fn = min(int(fade_out * sr), len(arr) // 2)
    if fn > 0:
        arr[-fn:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fn))))[:, None]
    return arr


def clean_voice_clip(in_path, out_wav, lead_pad=0.08, tail_gap=0.32, sr=48000, speech_db=-34.0):
    """
    Clean clone-TTS (e.g. Doubao seed-icl) voice clips:
    detect true speech boundaries via 10ms RMS energy, remove trailing -47dB breath/room artifacts,
    preserve 65ms consonant decay + 35ms cosine fade-out, and pad with pure digital silence.
    """
    require_numpy()
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", in_path, "-f", "s16le", "-ac", "2", "-ar", str(sr), "-"])
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64).reshape(-1, 2) / 32768.0
    mono = arr.mean(axis=1)
    win = int(0.010 * sr)
    n_win = len(mono) // win
    if n_win > 0:
        rms_db = np.array([
            20.0 * np.log10(np.sqrt(np.mean(mono[k * win:(k + 1) * win] ** 2)) + 1e-9)
            for k in range(n_win)
        ])
        active = np.where(rms_db > speech_db)[0]
    else:
        active = np.array([])
    if len(active) > 0:
        s0 = max(0, active[0] * win - int(0.020 * sr))
        s1 = min(len(arr), (active[-1] + 1) * win + int(0.065 * sr))
        seg = arr[s0:s1].copy()
    else:
        seg = arr.copy()
    fi = min(int(0.012 * sr), len(seg) // 4)
    fo = min(int(0.035 * sr), len(seg) // 3)
    if fi > 0:
        seg[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    if fo > 0:
        seg[-fo:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fo))))[:, None]
    lead_z = np.zeros((int(round(lead_pad * sr)), 2), dtype=np.float64)
    gap_z = np.zeros((int(round(tail_gap * sr)), 2), dtype=np.float64)
    out_arr = np.vstack([lead_z, seg, gap_z])
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((np.clip(out_arr, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())
    return len(out_arr) / sr


class AppleSfxKit:
    """Mix available local Apple sounds and external audio on a timeline."""

    def __init__(self, total_dur, sr=48000, fps=30):
        require_numpy()
        self.total_dur = float(total_dur)
        self.sr = int(sr)
        self.fps = int(fps)
        self.buf = np.zeros((int(round(self.sr * self.total_dur)), 2), dtype=np.float64)
        self.log = []

    def _anticipate(self, t_sec, frames=1):
        return t_sec - (frames / self.fps)

    def add_clip(self, t_sec, clip, gain=0.25, pan=0.0, label="custom"):
        i0 = int(round(t_sec * self.sr))
        if i0 < 0:
            clip = clip[-i0:]
            i0 = 0
        if i0 >= self.buf.shape[0] or len(clip) == 0:
            return
        i1 = min(i0 + len(clip), self.buf.shape[0])
        seg = clip[:i1 - i0] * gain
        l_g = np.sqrt(1.0 - max(0.0, pan))
        r_g = np.sqrt(1.0 + min(0.0, pan))
        self.buf[i0:i1, 0] += seg[:, 0] * l_g
        self.buf[i0:i1, 1] += seg[:, 1] * r_g
        self.log.append({"t": round(t_sec, 3), "label": label, "gain": gain, "pan": pan})

    def add_native(self, t_sec, sound_id, gain=0.22, pitch=1.0, max_dur=None, lowpass=None, fade_out=0.04, pan=0.0, anticipate_f=1):
        """Place any of the 83 Apple native sounds by short alias or catalog ID with studio shaping."""
        c = load_shaped_clip(sound_id, sr=self.sr, pitch=pitch, max_dur=max_dur, lowpass=lowpass, fade_out=fade_out)
        self.add_clip(self._anticipate(t_sec, anticipate_f), c, gain=gain, pan=pan, label=f"apple:{sound_id}")

    def add_file(self, t_sec, path, gain=0.28, pitch=1.0, max_dur=None, lowpass=None, fade_out=0.03, pan=0.0, anticipate_f=1, label=None):
        """Place any external Freesound CC0 or project audio file with studio shaping."""
        c = load_shaped_clip(path, sr=self.sr, pitch=pitch, max_dur=max_dur, lowpass=lowpass, fade_out=fade_out)
        self.add_clip(self._anticipate(t_sec, anticipate_f), c, gain=gain, pan=pan, label=label or os.path.basename(path))

    # --- 19 Curated Adaptive Presets ---
    def error_thump(self, t_sec, step=0, gain=None, pan=None):
        pt = max(0.84, 1.00 - step * 0.04)
        g = gain if gain is not None else min(0.28, 0.16 + step * 0.04)
        p = pan if pan is not None else max(-0.25, min(0.25, (step - 1) * 0.18))
        self.add_native(t_sec, "funk", gain=g, pitch=pt, max_dur=0.28, lowpass=6500, fade_out=0.05, pan=p)

    def stop_sub_thud(self, t_sec, extra_thud_path=None, gain=0.46):
        t0 = self._anticipate(t_sec, 1)
        if extra_thud_path and os.path.exists(extra_thud_path):
            c_sub = load_shaped_clip(extra_thud_path, sr=self.sr, pitch=0.95, max_dur=0.42, lowpass=320, highpass=30, fade_out=0.08)
            self.add_clip(t0, c_sub, gain=gain, label="stop_sub_thud(lowpass320)")
        else:
            n = int(0.36 * self.sr)
            t = np.linspace(0, 0.36, n, endpoint=False)
            freq = 115.0 * np.exp(-t * 16.0) + 42.0
            ph = 2.0 * np.pi * np.cumsum(freq) / self.sr
            mono = np.sin(ph) * np.exp(-t * 8.5) * 0.85
            self.add_clip(t0, np.stack([mono, mono], axis=1), gain=gain, label="stop_sub_thud(synth)")
        c_body = load_shaped_clip("funk", sr=self.sr, pitch=0.72, max_dur=0.18, lowpass=2200, fade_out=0.04)
        self.add_clip(t0, c_body, gain=0.18, label="stop_sub_body")

    def msg_send(self, t_sec, gain=0.26, pan=0.15):
        self.add_native(t_sec, "sent", gain=gain, max_dur=0.38, fade_out=0.04, pan=pan)

    def msg_reply(self, t_sec, gain=0.16, pan=-0.10):
        self.add_native(t_sec, "ack", gain=gain, max_dur=0.26, fade_out=0.04, pan=pan)

    def pipeline_steps(self, times_sec, gain=0.11, pan=0.22):
        for idx, ts in enumerate(times_sec):
            pt = PENTATONIC[min(idx, len(PENTATONIC) - 1)]
            self.add_native(ts, "tink", gain=gain, pitch=pt, max_dur=0.28, lowpass=9000, fade_out=0.05, pan=pan)

    def stamp_deliver(self, t_sec, gain_stamp=0.22, gain_chime=0.24, pan=0.18):
        self.add_native(t_sec, "funk", gain=gain_stamp, pitch=0.76, max_dur=0.20, lowpass=2400, fade_out=0.04, pan=pan)
        self.add_native(t_sec + 2.0 / self.fps, "pay", gain=gain_chime, max_dur=0.85, lowpass=11000, fade_out=0.12, pan=pan)

    def crown_sweep(self, start_sec, dur_frames, steps=9, sweep_start_f=6, end_margin_f=8, cols=3, gain=0.13):
        sweep_end_f = max(sweep_start_f + steps, dur_frames - end_margin_f)
        for i in range(steps):
            lf = sweep_start_f + (i / float(steps)) * (sweep_end_f - sweep_start_f)
            t_pip = start_sec + (lf - 1.0) / self.fps
            pt = 0.90 + (i / max(1, steps - 1)) * 0.26
            pan_x = ((i % cols) - (cols - 1) / 2.0) * 0.16 if cols > 1 else 0.0
            c_pip = load_shaped_clip("mkey", sr=self.sr, pitch=pt, max_dur=0.14, lowpass=6500, fade_out=0.03)
            self.add_clip(t_pip, c_pip, gain=gain, pan=pan_x, label=f"crown_sweep({i+1}/{steps})")
            if i == steps - 1:
                c_arr = load_shaped_clip("tink", sr=self.sr, pitch=1.335, max_dur=0.35, lowpass=9500, fade_out=0.06)
                self.add_clip(t_pip + 0.02, c_arr, gain=gain, pan=pan_x, label="crown_sweep_arrive")

    def celebrate_unlock(self, t_sec, gain=0.18, pitch=1.06):
        self.add_native(t_sec, "pay", gain=gain, pitch=pitch, max_dur=0.75, lowpass=10500, fade_out=0.12)

    def box_pop(self, t_sec, gain=0.20, pan=0.15):
        self.add_native(t_sec, "pop", gain=gain, max_dur=0.25, lowpass=7500, fade_out=0.05, pan=pan)

    def triple_like(self, times_sec, gain=0.19):
        ratios = [1.000, 1.25992, 1.49831]
        pans = [-0.20, 0.0, 0.20]
        for idx, ts in enumerate(times_sec[:3]):
            self.add_native(ts, "tink", gain=gain, pitch=ratios[idx], max_dur=0.36, lowpass=10000, fade_out=0.06, pan=pans[idx])

    def mouse_click_glow(self, t_sec, click_path=None, gain_click=0.36, gain_glow=0.16):
        if click_path and os.path.exists(click_path):
            self.add_file(t_sec, click_path, gain=gain_click, max_dur=0.22, fade_out=0.03, label="mouse_click")
        else:
            self.add_native(t_sec, "mkey", gain=gain_click * 0.75, pitch=1.35, max_dur=0.10, fade_out=0.02)
        self.add_native(t_sec + 2.0 / self.fps, "glass", gain=gain_glow, max_dur=0.68, lowpass=9000, fade_out=0.18)

    def ai_wake(self, t_sec, gain=0.22):
        self.add_native(t_sec, "ai_wake", gain=gain, max_dur=0.65, lowpass=10000, fade_out=0.08)

    def ai_confirm(self, t_sec, gain=0.22):
        self.add_native(t_sec, "ai_confirm", gain=gain, max_dur=0.55, lowpass=10000, fade_out=0.08)

    def screenshot_shutter(self, t_sec, gain=0.26):
        self.add_native(t_sec, "shutter", gain=gain, max_dur=0.45, lowpass=11000, fade_out=0.05)

    def trash_crumple(self, t_sec, gain=0.24):
        self.add_native(t_sec, "trash", gain=gain, max_dur=0.75, lowpass=9000, fade_out=0.08)

    def poof_vanish(self, t_sec, gain=0.20):
        self.add_native(t_sec, "poof", gain=gain, max_dur=0.40, lowpass=7500, fade_out=0.06)

    def plugin_mount(self, t_sec, gain=0.22):
        self.add_native(t_sec, "mount", gain=gain, max_dur=0.55, lowpass=10000, fade_out=0.08)

    def pen_stroke(self, t_sec, variant=1, gain=0.18):
        vid = f"pen{max(1, min(4, int(variant)))}"
        self.add_native(t_sec, vid, gain=gain, max_dur=0.45, lowpass=8500, fade_out=0.05)

    def key_tap(self, t_sec, gain=0.16, pitch=1.0):
        self.add_native(t_sec, "key_tap", gain=gain, pitch=pitch, max_dur=0.16, lowpass=8000, fade_out=0.03)

    def save_wav(self, out_path):
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        mix = np.clip(self.buf, -0.92, 0.92)
        with wave.open(out_path, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(self.sr)
            wf.writeframes((mix * 32767.0).astype(np.int16).tobytes())
        return out_path


def zero_latency_mux(video_in, voice_wav, sfx_wav, out_mp4, vo_gain=1.35, sfx_gain=0.92):
    """Mix narration and effects with latency compensation and copy the video stream."""
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", video_in, "-i", voice_wav, "-i", sfx_wav,
        "-filter_complex",
        f"[1:a]volume={vo_gain},alimiter=limit=0.92:attack=2:release=40:level=0:latency=1[vo];"
        f"[2:a]volume={sfx_gain}[sfx];"
        "[vo][sfx]amix=inputs=2:duration=first:normalize=0,"
        "alimiter=limit=0.96:attack=2:release=40:level=0:latency=1[aout]",
        "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", out_mp4,
    ]
    subprocess.run(cmd, check=True)


def cli_inspect():
    items = load_catalog()
    available = [item for item in items if catalog_path(item)]
    print(f"Apple catalog: {len(available)}/{len(items)} files available locally")
    for category in sorted({item["category"] for item in items}):
        total = sum(item["category"] == category for item in items)
        found = sum(item["category"] == category for item in available)
        print(f"  {category}: {found}/{total}")
    print(f"\nAliases ({len(ALIASES)}): " + ", ".join(sorted(ALIASES)))
    print(f"\nPresets ({len(PRESETS)}): " + ", ".join(PRESETS))


def cli_search(args):
    results = []
    for item in search_catalog(args.query, category=args.category, max_seconds=args.max_seconds, limit=args.limit):
        path = catalog_path(item)
        results.append({
            "id": item["id"],
            "name": item["name"],
            "category": item["category"],
            "seconds": item["seconds"],
            "available": path is not None,
            "path": str(path) if path else None,
            "tags": item["tags"],
        })
    print(json.dumps(results, ensure_ascii=False, indent=2))


def cli_get(output, ids):
    sources = {}
    for name in ids:
        item = find_sound(name)
        path = catalog_path(item) if item else None
        if path is None:
            raise FileNotFoundError(f"Apple sound unavailable: {name}. Run inspect or use Freesound.")
        sources[item["id"]] = (item, path)
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for sound_id, (item, path) in sources.items():
        with decodable_path(path, item) as source:
            destination = output / f"{sound_id}{source.suffix.lower()}"
            if destination.exists():
                if destination.read_bytes() != source.read_bytes():
                    raise FileExistsError(f"Existing audio differs: {destination}")
            else:
                with TemporaryDirectory(prefix=".apple-sfx-", dir=output) as temp:
                    staged = Path(temp) / destination.name
                    shutil.copyfile(source, staged)
                    staged.replace(destination)
        record = destination.with_suffix(".source.json")
        metadata = {
            "id": sound_id, "name": item["name"], "category": item["category"],
            "source": "Apple system audio", "system_path": item["system_path"],
            "format": destination.suffix[1:], "sha256": sha256(destination.read_bytes()).hexdigest(),
        }
        record.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        results.append({"id": sound_id, "audio": str(destination.resolve()),
                        "provenance": str(record.resolve())})
    print(json.dumps(results, ensure_ascii=False, indent=2))


def cli_render(cues_json, out_wav):
    with open(cues_json, encoding="utf-8") as cue_file:
        spec = json.load(cue_file)
    kit = AppleSfxKit(total_dur=spec["total_dur"], sr=spec.get("sr", 48000), fps=spec.get("fps", 30))
    for cue in spec.get("cues", []):
        kind = cue["preset"]
        args = {k: v for k, v in cue.items() if k != "preset"}
        if kind == "file":
            kit.add_file(**args)
        elif kind == "native":
            kit.add_native(**args)
        elif kind in PRESETS:
            getattr(kit, kind)(**args)
        else:
            raise ValueError(f"Unknown preset: {kind}")
    kit.save_wav(out_wav)
    print(f"Rendered {len(kit.log)} cues -> {out_wav}")


def main():
    p = argparse.ArgumentParser(description="Search, export, and mix offline Apple sound effects")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("inspect", help="Show available local audio and preset names")
    ps = sub.add_parser("search", help="Offline semantic search across all 83 Apple native sounds (CN/EN)")
    ps.add_argument("query", nargs="?", default="")
    ps.add_argument("--category", default=None)
    ps.add_argument("--max-seconds", type=float, default=None)
    ps.add_argument("--limit", type=int, default=8)
    pg = sub.add_parser("get", help="Export local Apple audio to a project folder")
    pg.add_argument("output", type=Path)
    pg.add_argument("ids", nargs="+")
    pr = sub.add_parser("render", help="Render SFX WAV from JSON cue sheet")
    pr.add_argument("cues_json")
    pr.add_argument("out_wav")
    pm = sub.add_parser("mux", help="Zero-latency mux video + voiceover + sfx")
    pm.add_argument("video_in")
    pm.add_argument("voice_wav")
    pm.add_argument("sfx_wav")
    pm.add_argument("out_mp4")
    pm.add_argument("--vo-gain", type=float, default=1.35)
    pm.add_argument("--sfx-gain", type=float, default=0.92)
    args = p.parse_args()
    if args.cmd == "inspect":
        cli_inspect()
    elif args.cmd == "search":
        cli_search(args)
    elif args.cmd == "get":
        cli_get(args.output, args.ids)
    elif args.cmd == "render":
        cli_render(args.cues_json, args.out_wav)
    elif args.cmd == "mux":
        zero_latency_mux(args.video_in, args.voice_wav, args.sfx_wav, args.out_mp4, args.vo_gain, args.sfx_gain)
        print("Muxed ->", args.out_mp4)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"sound: {error}") from None
