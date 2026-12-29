# app/services/api_clients/gemini_common.py
"""Settings and error classification shared by every google-genai client."""

from typing import Optional

# google-genai 3.x defaults to v1, which has no Live API, ephemeral tokens or
# transcription_config. The browser's live WebSocket URL is v1beta as well.
GEMINI_HTTP_OPTIONS = {"api_version": "v1beta"}


def gemini_error_status(exc: BaseException) -> Optional[int]:
    """Return the HTTP status of a google-genai error, or None if it has none.

    The SDK has two unrelated error hierarchies: ``models`` and ``files`` raise
    ``google.genai.errors.APIError`` (``.code``), while ``interactions`` raises
    private classes that only expose ``.status_code``.

    Google answers an invalid API key with 400 INVALID_ARGUMENT, so that case
    is reported as 401.
    """
    status = getattr(exc, "code", None)
    if not isinstance(status, int):
        status = getattr(exc, "status_code", None)
    if not isinstance(status, int):
        return None
    if status == 400 and ("API_KEY_INVALID" in str(exc) or "API key not valid" in str(exc)):
        return 401
    return status
