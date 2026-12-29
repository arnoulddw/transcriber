# app/services/api_clients/llm/gemini_client.py
# Client for interacting with the Google Gemini API for LLM tasks.

from app.logging_config import get_logger
# --- MODIFIED: Remove current_app import, add Dict ---
from typing import Optional, Dict, Any, List, Tuple, Type
# --- END MODIFIED ---

# Import Base Class and LLM exceptions
from .base_llm_client import BaseLLMClient
from app.services.api_clients.gemini_common import GEMINI_HTTP_OPTIONS, gemini_error_status
from app.services.api_clients.exceptions import (
    LlmApiError,
    LlmConfigurationError,
    LlmGenerationError,
    LlmAuthenticationError, # Although Gemini uses API key, keep for consistency
    LlmRateLimitError,
    LlmSafetyError
)

# Import Google GenAI library and specific errors
try:
    from google import genai
    from google.genai import types as genai_types
    GOOGLE_GENAI_AVAILABLE = True
    get_logger(__name__).debug("Google GenAI library and types imported successfully.")
except ImportError as e:
    _import_error_message = str(e)
    get_logger(__name__).warning(f"Failed to import google-genai or dependencies: {_import_error_message}. Gemini workflows will not be available.")
    genai = None
    genai_types = None
    GOOGLE_GENAI_AVAILABLE = False


def _supports_thinking_budget(model_name: Optional[str]) -> bool:
    """Return True for Gemini models where thinking can be disabled with a zero budget."""
    if not model_name:
        return False
    normalized = model_name.lower().strip()
    return normalized.startswith(("gemini-2.5-flash", "gemini-2.5-flash-lite"))


class GeminiClient(BaseLLMClient):
    """Handles LLM requests using the Google Gemini API."""

    # Resolves display names from the catalog (single source of truth).
    CATALOG_MODEL_CODE = "gemini"

    DEFAULT_MODEL = "gemini-3.0-flash"

    # --- MODIFIED: Accept config in _initialize_client ---
    def _initialize_client(self, api_key: str, config: Dict[str, Any]) -> None:
        """Initializes the Gemini client using genai.Client."""
        if not GOOGLE_GENAI_AVAILABLE:
            raise ValueError(f"Google GenAI library not installed (Import Error: {_import_error_message}).")
        try:
            # Use genai.Client as shown in the working code and documentation snippet
            self.client = genai.Client(api_key=api_key, http_options=GEMINI_HTTP_OPTIONS)
            # Get model name using the passed config
            self.model_name = self._get_model_name(config) # Store model name for use in generate_text
            self.logger.debug(f"Google GenAI client initialized successfully (will use model '{self.model_name}').")
        except Exception as e:
            # Let the base class handle wrapping this in LlmConfigurationError
            raise ValueError(f"Gemini client initialization failed: {e}") from e
    # --- END MODIFIED ---

    # --- MODIFIED: Accept config in _get_model_name and update default ---
    def _get_model_name(self, config: Dict[str, Any]) -> str:
        """Gets the Gemini default model name from the passed config dictionary.

        Provider-native constant only: callers pass the operation's model
        explicitly, and a config default like WORKFLOW_LLM_MODEL (an
        OpenRouter slug) would be invalid when sent to the Gemini API.
        """
        return self.DEFAULT_MODEL
    # --- END MODIFIED ---

    def generate_text(self, prompt: str, **kwargs) -> str:
        """
        Generates text based on a single prompt using the configured Gemini model.
        Uses the initialized genai.Client instance.

        Args:
            prompt: The input prompt string.
            **kwargs: Supports 'max_tokens', 'temperature'.

        Returns:
            The generated text string.

        Raises:
            LlmConfigurationError: If client is not initialized.
            LlmRateLimitError, LlmSafetyError, LlmGenerationError, Exception.
        """
        if not self.client:
             raise LlmConfigurationError("Gemini client not initialized.", provider=self._get_api_name())
        if not GOOGLE_GENAI_AVAILABLE:
             raise LlmConfigurationError("Gemini library not available.", provider=self._get_api_name())

        logger = get_logger(__name__, model=self.model_name, component=self._get_api_name())
        logger.debug("Generating text...")
 
        # --- MODIFIED: Get config values from self.config (stored by base class) ---
        max_output_tokens = kwargs["max_tokens"] if "max_tokens" in kwargs else self.config.get('WORKFLOW_MAX_OUTPUT_TOKENS', 1024)
        temperature = kwargs.get("temperature", 0.7)
        # --- END MODIFIED ---

        # Define safety settings (adjust thresholds as needed)
        safety_settings_list = [
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
            ),
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
            ),
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
            ),
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
            ),
        ]

        generation_config_kwargs = {
            "temperature": temperature,
            "safety_settings": safety_settings_list,
            # These requests never provide tools, so automatic function
            # calling only produces an SDK advisory and should stay disabled.
            "automatic_function_calling": genai_types.AutomaticFunctionCallingConfig(
                disable=True
            ),
        }
        if max_output_tokens is not None:
            generation_config_kwargs["max_output_tokens"] = max_output_tokens
        actual_model = kwargs.get('model', self.model_name)
        if kwargs.get("disable_thinking"):
            if hasattr(genai_types, "ThinkingConfig"):
                if _supports_thinking_budget(actual_model):
                    generation_config_kwargs["thinking_config"] = genai_types.ThinkingConfig(
                        thinking_budget=0,
                        include_thoughts=False,
                    )
                    logger.debug("Gemini thinking disabled for this request.")
                else:
                    logger.warning(f"Gemini thinking disable requested, but model '{actual_model}' does not support thinking budgets.")
            else:
                logger.warning("Gemini thinking disable requested, but ThinkingConfig is unavailable in this SDK.")
        generation_config = genai_types.GenerateContentConfig(**generation_config_kwargs)

        try:
            # Respect model overridden in kwargs, fallback to client's default model
            logger.info(f"Using actual_model: {actual_model}")
            response = self.client.models.generate_content(
                model=actual_model,
                contents=[prompt],
                config=generation_config
            )

            prompt_feedback = getattr(response, "prompt_feedback", None)
            block_reason = getattr(prompt_feedback, "block_reason", None)
            if block_reason:
                block_reason_str = getattr(block_reason, "name", str(block_reason))
                logger.warning(f"API call returned no valid text. Block Reason: {block_reason_str}")
                raise LlmSafetyError(
                    f"Gemini: Prompt blocked by safety settings (Reason: {block_reason_str}). Please revise your prompt.",
                    provider=self._get_api_name(),
                )

            # Response checking logic remains the same
            try:
                generated_text = response.text
            except ValueError as ve:
                 block_reason_str = "Unknown"
                 try:
                     if response.prompt_feedback and response.prompt_feedback.block_reason:
                         block_reason_str = response.prompt_feedback.block_reason.name
                 except AttributeError: pass
                 logger.warning(f"API call returned no valid text. Block Reason: {block_reason_str}")
                 raise LlmSafetyError(f"Gemini: Prompt blocked by safety settings (Reason: {block_reason_str}). Please revise your prompt.", provider=self._get_api_name()) from ve
            except AttributeError:
                 logger.warning(f"API response object missing 'text' attribute. Response: {response}")
                 raise LlmGenerationError("Received an unexpected response format from the Gemini API.", provider=self._get_api_name())

            if not generated_text:
                 logger.warning(f"API call returned empty text. Response: {response}")
                 raise LlmGenerationError("Gemini API returned an empty result.", provider=self._get_api_name())

            logger.info("Content generation successful.")
            return generated_text.strip()

        except LlmApiError:
            raise
        except Exception as e:
            status = gemini_error_status(e)
            if status in (401, 403):
                logger.error(f"Authentication error: {e}")
                raise LlmAuthenticationError(f"Gemini: {e}", provider=self._get_api_name()) from e
            if status == 429:
                logger.warning(f"Rate limit error: {e}")
                raise LlmRateLimitError(f"Gemini: {e}", provider=self._get_api_name()) from e
            if status == 400 and "safety settings" in str(e).lower():
                raise LlmSafetyError(f"Gemini: {e}", provider=self._get_api_name()) from e
            if status is not None:
                logger.error(f"API call failed: {e}", exc_info=True)
                raise LlmGenerationError(f"Gemini API Error: {e}", provider=self._get_api_name()) from e
            logger.error(f"Unexpected error during content generation: {e}", exc_info=True)
            raise LlmGenerationError(f"Unexpected error during Gemini generation: {e}", provider=self._get_api_name()) from e

    # --- chat_completion and get_embedding remain NotImplemented ---
    def chat_completion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        self.logger.warning("chat_completion is not yet fully implemented for Gemini.")
        raise NotImplementedError("Gemini chat_completion is not implemented.")

    def get_embedding(self, text: str, **kwargs) -> List[float]:
        self.logger.warning("get_embedding is not yet implemented for Gemini.")
        raise NotImplementedError("Gemini get_embedding is not implemented.")

    def _get_retryable_errors(self) -> Tuple[Type[Exception], ...]:
        """Return the mapped errors worth retrying."""
        return (LlmRateLimitError,)
