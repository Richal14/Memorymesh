"""Voice typing for browsers without good built-in speech recognition.

iPhones, iPads, Firefox and Safari record a short audio clip in the browser
and send it to POST /transcribe. This module turns it into text with Groq's
free Whisper speech-to-text service (an OpenAI-compatible API, so the same
`openai` library works).

Privacy: the audio only ever lives in memory. It is never written to disk or
to the database, and it is dropped as soon as the text comes back.

It is optional, like the AI: without GROQ_API_KEY the endpoint simply says
voice recording isn't set up, and everything else keeps working.
"""

from openai import OpenAI

from memorymesh import config

# 30 seconds of compressed speech is well under 1 MB; anything far bigger is
# not a voice note from our mic button.
MAX_AUDIO_BYTES = 5 * 1024 * 1024

# The languages the mic button offers (Whisper's language codes).
LANGUAGES = {"en": "English", "hi": "Hindi", "kn": "Kannada"}

# Browser recording formats -> a file name Whisper recognises.
# iPhones record "audio/mp4" (AAC), Chrome "audio/webm", Firefox "audio/ogg".
FILE_NAMES = {
    "audio/mp4": "voice.mp4", "audio/x-m4a": "voice.m4a", "audio/m4a": "voice.m4a",
    "audio/aac": "voice.m4a", "video/mp4": "voice.mp4",
    "audio/webm": "voice.webm", "video/webm": "voice.webm",
    "audio/ogg": "voice.ogg", "audio/wav": "voice.wav", "audio/x-wav": "voice.wav",
    "audio/mpeg": "voice.mp3",
}


class VoiceError(Exception):
    """Something went wrong; the message is friendly and safe to show."""


def base_type(content_type: str | None) -> str:
    """'audio/webm;codecs=opus' -> 'audio/webm'."""
    return (content_type or "").split(";")[0].strip().lower()


def file_name(content_type: str | None) -> str | None:
    """The file name to send for this recording format, or None if unsupported."""
    return FILE_NAMES.get(base_type(content_type))


def make_client() -> OpenAI:
    """A client for Groq's speech-to-text API (only called when a key is set)."""
    return OpenAI(api_key=config.groq_api_key(), base_url=config.GROQ_BASE_URL,
                  timeout=config.LLM_TIMEOUT_SECONDS)


def transcribe(audio: bytes, content_type: str | None, language: str = "en") -> str:
    """Turn one short recording into text. Raises VoiceError with a friendly message."""
    if not config.voice_configured():
        raise VoiceError("Recording voice isn't set up on this server yet. You can still type.")
    if not audio:
        raise VoiceError("The recording was empty. Tap the microphone and try again.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise VoiceError("That recording is too long. Please keep it under 30 seconds.")
    name = file_name(content_type)
    if name is None:
        raise VoiceError("This browser recorded in a format I can't read. You can still type.")
    if language not in LANGUAGES:
        language = "en"
    try:
        reply = make_client().audio.transcriptions.create(
            model=config.voice_model(),
            file=(name, audio, base_type(content_type)),
            language=language,
            temperature=0,
            response_format="json",
        )
    except Exception as error:
        # Never show the raw error: it could mention the service's internals.
        raise VoiceError("I couldn't turn that into words right now. Please try again, or type.") from error
    finally:
        del audio  # drop our reference to the recording straight away
    text = (getattr(reply, "text", "") or "").strip()
    if not text:
        raise VoiceError("I didn't hear any words. Tap the microphone and try again.")
    return text
