"""Phase 2 voice input: push-to-talk recording + transcription.

Recording uses sounddevice when installed. Transcription prefers Gemini
audio (fast, English/Hindi/Hinglish, same key as the planner) and falls
back to local faster-whisper when installed. Audio is never stored.
"""
from __future__ import annotations

import io
import re
import wave
from pathlib import Path


class VoiceUnavailable(RuntimeError):
    pass


def voice_status() -> dict[str, bool]:
    import importlib.util

    def available(name: str) -> bool:
        try:
            return importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            return False

    return {"sounddevice": available("sounddevice"), "faster_whisper": available("faster_whisper")}


def clean_transcript(text: str) -> str:
    """Normalise a transcript into a command: trim quotes/filler punctuation."""
    cleaned = re.sub(r"\s+", " ", (text or "")).strip().strip('"').strip()
    cleaned = re.sub(r"^(sam ai|sam|hey sam)[,:\s]+", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip(" .")


def normalize_pcm16(data: bytes, target_peak: int = 26000) -> bytes:
    """Boost quiet microphone audio so the first word is not lost."""
    import array

    samples = array.array("h")
    samples.frombytes(data[: len(data) - (len(data) % 2)])
    peak = max((abs(s) for s in samples), default=0)
    if peak == 0 or peak >= target_peak:
        return data
    gain = target_peak / peak
    boosted = array.array("h", [max(-32767, min(32767, int(s * gain))) for s in samples])
    return boosted.tobytes()


def record_wav_bytes(seconds: float = 7.0, sample_rate: int = 16000) -> bytes:
    """Record microphone audio and return WAV bytes. Nothing is saved."""
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise VoiceUnavailable(
            "Voice recording needs sounddevice: pip install -r requirements-phase2.txt"
        ) from exc
    frames = int(seconds * sample_rate)
    try:
        recording = sd.rec(frames, samplerate=sample_rate, channels=1, dtype="int16")
        sd.wait()
    except Exception as exc:  # missing numpy / no microphone / device busy
        raise VoiceUnavailable(
            f"Microphone recording failed: {exc}. "
            "Install Phase 2 deps: pip install -r requirements-phase2.txt"
        ) from exc
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(normalize_pcm16(recording.tobytes()))
    return buffer.getvalue()


def transcribe_gemini(settings, audio_bytes: bytes, mime_type: str = "audio/wav") -> str:
    """Transcribe with Gemini audio using the planner key/model."""
    if not settings.gemini_key_present:
        raise VoiceUnavailable("Gemini key not found in .env; voice transcription needs it.")
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise VoiceUnavailable("google-genai is not installed; run pip install -r requirements.txt") from exc
    client = genai.Client(api_key=settings.gemini_api_key)
    try:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=[
                "Transcribe this voice command exactly as spoken, every word including the first. It may be English, "
                "Hindi, or Hinglish. Reply with the transcript only, no explanation.",
                types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            ],
            config=types.GenerateContentConfig(
                temperature=0.0,
                max_output_tokens=256,
                http_options=types.HttpOptions(timeout=45_000),
            ),
        )
    except Exception as exc:
        raise VoiceUnavailable(f"Gemini transcription failed: {exc}") from exc
    transcript = clean_transcript(response.text or "")
    if not transcript:
        raise VoiceUnavailable("Could not hear a command. Try again closer to the microphone.")
    return transcript


def transcribe_file(path: str | Path, language: str | None = None) -> str:
    """Transcribe an audio file with local faster-whisper when installed."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise VoiceUnavailable(
            "Local transcription needs faster-whisper: pip install faster-whisper. "
            "Gemini voice transcription works without it."
        ) from exc
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(path), language=language)
    return clean_transcript(" ".join(segment.text.strip() for segment in segments))


def transcribe_groq(settings, audio_bytes: bytes) -> str:
    """Transcribe with Groq Whisper (multipart upload, stdlib HTTP)."""
    import json as _json
    import urllib.request
    import uuid

    if not getattr(settings, "groq_key_present", False):
        raise VoiceUnavailable("Groq key not found in .env.")
    boundary = uuid.uuid4().hex
    body = b""
    for name, value in [("model", "whisper-large-v3-turbo"), ("response_format", "json")]:
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n"
                 f"{value}\r\n").encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"command.wav\"\r\nContent-Type: audio/wav\r\n\r\n").encode()
    body += audio_bytes + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        data=body,
        headers={"Authorization": f"Bearer {settings.groq_api_key}",
                 "Content-Type": f"multipart/form-data; boundary={boundary}",
                 "User-Agent": "SamAI/0.4 (Windows)"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            data = _json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]  # HTTPError body
        except Exception:
            pass
        raise VoiceUnavailable(f"Groq transcription failed: {exc} {detail}".strip()) from exc
    return clean_transcript(str(data.get("text", "")))


def transcribe_local(audio_bytes: bytes, model_size: str = "small") -> str:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise VoiceUnavailable("faster-whisper not installed") from exc
    import tempfile, os
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(audio_bytes); path = f.name
    try:
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        segments, _info = model.transcribe(path, vad_filter=True)
        return clean_transcript(" ".join(s.text for s in segments))
    except Exception as exc:
        raise VoiceUnavailable(f"Local transcription failed: {exc}") from exc
    finally:
        try: os.unlink(path)
        except OSError: pass

def listen_for_command(settings, seconds: float = 7.0) -> str:
    """Record once; Gemini transcription first, Groq Whisper fallback."""
    audio = record_wav_bytes(seconds=seconds)
    try:
        text = transcribe_local(audio)
        if text:
            return text
    except VoiceUnavailable:
        pass
    try:
        return transcribe_gemini(settings, audio)
    except VoiceUnavailable:
        return transcribe_groq(settings, audio)
