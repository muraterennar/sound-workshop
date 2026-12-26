"""A template for plugging any text-to-speech model into Sound Workshop.

Sound Workshop can use every speech program that takes some text and writes a
WAV file. If your model is a Python library rather than a command, wrap it with
a script like this one, then add it in the window (Voice tab > Add or manage
voices > Add another speech program) with a command such as:

    /path/to/your/env/bin/python /path/to/tts_wrapper.py --text {text} --out {out} --emotion {emotion} --intensity {intensity} --reference {reference}

Use the Python of the environment where your model is installed; it does not
have to be Sound Workshop's. `{reference}` is the path of a short clip of the
voice in that emotion, if you put one at `voices/<voice name>/<emotion>.wav`
(or `neutral.wav`); it is empty otherwise.

Replace the body of `synthesize` with your model. As written, this file only
produces a test tone, so you can check the wiring before the model is in place.
"""
import argparse
import math
import struct
import wave


def synthesize(text: str, emotion: str, intensity: float, reference: str) -> tuple[list[float], int]:
    """Return (mono samples between -1 and 1, sample rate).

    Replace this with your model, for example:

        audio = model.generate(text, audio_prompt_path=reference or None)
        return audio.tolist(), model.sample_rate
    """
    rate = 22050
    seconds = max(0.4, 0.06 * len(text))
    return [0.3 * math.sin(2 * math.pi * 220 * i / rate) for i in range(int(rate * seconds))], rate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--emotion", default="neutral")
    parser.add_argument("--intensity", type=float, default=0.6)
    parser.add_argument("--reference", default="")
    args = parser.parse_args()
    samples, rate = synthesize(args.text, args.emotion, args.intensity, args.reference)
    with wave.open(args.out, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples))


if __name__ == "__main__":
    main()
