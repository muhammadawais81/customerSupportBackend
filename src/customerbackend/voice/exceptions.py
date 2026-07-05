class VoiceError(Exception):
    """Base exception for voice module errors."""

    def __init__(self, message: str, status_code: int = 500):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class InvalidAudioError(VoiceError):
    def __init__(self, message: str = "Invalid or unsupported audio file"):
        super().__init__(message, status_code=400)


class EmptyAudioError(VoiceError):
    def __init__(self, message: str = "Audio file is empty"):
        super().__init__(message, status_code=400)


class AudioTooLargeError(VoiceError):
    def __init__(self, message: str = "Audio file exceeds maximum allowed size"):
        super().__init__(message, status_code=413)


class SpeechToTextError(VoiceError):
    def __init__(self, message: str = "Speech recognition failed"):
        super().__init__(message, status_code=502)


class TextToSpeechError(VoiceError):
    def __init__(self, message: str = "Voice generation failed"):
        super().__init__(message, status_code=502)


class InvalidElevenLabsApiKeyError(VoiceError):
    def __init__(self, message: str = "Invalid API Key"):
        super().__init__(message, status_code=401)


class ElevenLabsPermissionError(VoiceError):
    def __init__(
        self,
        message: str = (
            "ElevenLabs API key is missing the voices_read permission. "
            "Create a new API key at elevenlabs.io → Profile → API Keys "
            "and enable 'voices_read', or pass voice_id in the voice request."
        ),
    ):
        super().__init__(message, status_code=403)


class VoiceNotAvailableError(VoiceError):
    def __init__(
        self,
        message: str = "Voice is not available on the current subscription.",
    ):
        super().__init__(message, status_code=402)


class NoUsableVoicesError(VoiceError):
    def __init__(self, message: str = "No usable voices available on your ElevenLabs account."):
        super().__init__(message, status_code=402)


class VoiceTimeoutError(VoiceError):
    def __init__(self, message: str = "Voice processing timed out"):
        super().__init__(message, status_code=504)
