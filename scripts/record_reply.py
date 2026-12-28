"""Record a short, consented microphone sample to a private local PCM WAV."""
from __future__ import annotations

import argparse
import sys
import time
import wave
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NAMES = {"od-IN": "odia", "hi-IN": "hindi", "en-IN": "english"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", choices=NAMES, required=True)
    parser.add_argument("--seconds", type=int, default=8, choices=range(3, 16), metavar="3-15")
    parser.add_argument("--consent-recorded", action="store_true", required=True,
                        help="Confirm you consent, or have obtained consent from the speaker.")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing sample for this language.")
    args = parser.parse_args()
    output = ROOT / "data" / "private" / f"human_{NAMES[args.lang]}.wav"
    if output.exists() and not args.overwrite:
        parser.error(f"{output.name} already exists; use --overwrite to replace it.")

    import sounddevice as sd

    try:
        info = sd.query_devices(kind="input")
        sample_rate = int(info["default_samplerate"])
        print(f"Microphone: {info['name']}")
        for remaining in (3, 2, 1):
            print(f"Speak in {remaining}...", flush=True)
            time.sleep(1)
        print(f"Recording for {args.seconds} seconds. Speak now.", flush=True)
        samples = sd.rec(args.seconds * sample_rate, samplerate=sample_rate, channels=1, dtype="int16")
        sd.wait()
        output.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(output), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(samples.astype("<i2", copy=False).tobytes())
        print(f"Saved private sample: {output.relative_to(ROOT)}")
        return 0
    except (sd.PortAudioError, OSError, ValueError) as exc:
        print(f"Recording failed: {type(exc).__name__}. Check the microphone and permissions.", file=sys.stderr)
        return 1
    finally:
        sd.stop()


if __name__ == "__main__":
    raise SystemExit(main())
