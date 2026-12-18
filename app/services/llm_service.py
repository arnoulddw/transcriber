import logging

# app/services/llm_service.py
# Handles business logic related to Large Language Model (LLM) interactions.

from app.logging_config import get_logger
from typing import Optional, Dict, Any, List, Tuple, Type
# --- MODIFIED: Import current_app ---
from flask import current_app
# --- END MODIFIED ---

# Import client factory and base client/exceptions
from app.services.api_clients import get_llm_client
from app.services.api_clients.llm.base_llm_client import BaseLLMClient
from app.services.api_clients.exceptions import LlmApiError, LlmConfigurationError, LlmGenerationError, LlmSafetyError

# Import user_service for fetching user-specific API keys
from app.services import user_service # Added import
# --- MODIFIED: Import user_model for fetching user object ---
from app.models import user as user_model
from app.models import llm_operation as llm_operation_model
from app.models import llm_catalog as llm_catalog_model
from app.database import close_db
from app.services.pricing_service import get_price as get_pricing_service_price, PricingServiceError
from app.services import access_service
# --- END MODIFIED ---
 
 # Import models if needed (e.g., for logging operations)
 # from app.models import llm_operation as llm_operation_model

class LlmServiceError(Exception):
    """Custom exception for LLM service errors."""
    pass


def _key_service_for_provider(provider_name: str) -> Optional[str]:
    """Map an LLM provider name to the API-key service that pays for it."""
    name = provider_name.upper()
    if name.startswith("OPENROUTER"):
        return "openrouter"
    if name.startswith("GEMINI"):
        return "gemini"
    if name.startswith(("OPENAI", "GPT")):
        return "openai"
    return None


def _resolve_llm_api_key(provider_name: str, user_id: Optional[int], model: Optional[str]) -> str:
    """Return the key that pays for an LLM call.

    Calls made for a user follow the transcription rule in
    ``user_service.resolve_provider_api_key``: in team mode a user who manages
    their own keys must have saved one, and does not fall back to the .env key.
    Calls without a user (system tasks) use the .env key.
    """
    key_service_name = _key_service_for_provider(provider_name)
    if not key_service_name:
        raise LlmConfigurationError(
            f"Unknown LLM provider '{provider_name}': no API key service.", provider=provider_name
        )
    if user_id is None:
        api_key = access_service.env_provider_key(key_service_name)
        if not api_key:
            raise LlmConfigurationError(
                f"API key for LLM provider '{provider_name}' is not configured.", provider=provider_name
            )
        return api_key

    user = user_model.get_user_by_id(user_id)
    if not user:
        raise LlmConfigurationError(
            f"User {user_id} not found; cannot choose an API key.", provider=provider_name
        )
    try:
        return user_service.resolve_provider_api_key(user, key_service_name, model)
    except user_service.ApiKeyDecryptionError:
        # A broken stored key must fail loudly, never fall back to another key.
        raise
    except user_service.MissingApiKeyError as missing:
        raise LlmConfigurationError(str(missing), provider=provider_name) from missing


def get_provider_for_model_code(model_code: Optional[str]) -> Optional[str]:
    """
    Resolves the configured LLM provider for a given model code.
    Returns the provider name in uppercase (matching config conventions) or None if not found.
    """
    if not model_code:
        return None
    candidate = model_code.strip()
    if not candidate:
        return None

    try:
        model_entry = llm_catalog_model.get_model_by_code(candidate)
        if model_entry and model_entry.get("provider"):
            return str(model_entry["provider"]).upper()
    except Exception as catalog_err:
        logging.warning(f"[LLM Service] Failed to resolve provider from LLM catalog for model '{candidate}': {catalog_err}", exc_info=True)

    providers = current_app.config.get('LLM_PROVIDERS', [])
    for provider in providers:
        config_key = f"{provider.upper()}_MODELS"
        models = current_app.config.get(config_key, [])
        for model_entry in models:
            if candidate == (model_entry or '').strip():
                return provider.upper()
    return None


def resolve_user_model_preference(user: Any, attribute_name: str) -> Optional[Tuple[str, str]]:
    """Return an allowed user's selected model and its provider, if any."""
    candidate = getattr(user, attribute_name, None)
    if not isinstance(candidate, str):
        return None
    candidate = candidate.strip()
    if not candidate:
        return None

    model_entry = None
    try:
        model_entry = llm_catalog_model.get_model_by_code(candidate)
    except Exception as catalog_err:
        logging.warning(
            "[LLM Service] Failed to validate user model preference '%s': %s",
            candidate,
            catalog_err,
        )

    if model_entry:
        if model_entry.get('is_active') is False:
            logging.warning("[LLM Service] Ignoring inactive user model preference '%s'.", candidate)
            return None
        permission_key = model_entry.get('permission_key')
        if permission_key and not user.has_permission(permission_key):
            logging.warning(
                "[LLM Service] Ignoring user model preference '%s' without permission '%s'.",
                candidate,
                permission_key,
            )
            return None

    provider = (model_entry or {}).get('provider') or get_provider_for_model_code(candidate)
    if not provider:
        logging.warning("[LLM Service] Ignoring unknown user model preference '%s'.", candidate)
        return None
    return str(provider).upper(), candidate

def resolve_role_model_override(model_candidate: Optional[str]) -> Optional[Tuple[str, str]]:
    """Return an active catalog model's code and provider for a role default.

    Mirrors ``resolve_user_model_preference``: retired (inactive) or unknown
    models are rejected so a stale role default cannot keep running a model
    that was deactivated in the admin catalog.
    """
    if not isinstance(model_candidate, str):
        return None
    candidate = model_candidate.strip()
    if not candidate:
        return None

    model_entry = None
    try:
        model_entry = llm_catalog_model.get_model_by_code(candidate)
    except Exception as catalog_err:
        logging.warning(
            "[LLM Service] Failed to validate role model override '%s': %s",
            candidate,
            catalog_err,
        )

    if model_entry and model_entry.get('is_active') is False:
        logging.warning("[LLM Service] Ignoring inactive role model override '%s'.", candidate)
        return None

    provider = (model_entry or {}).get('provider') or get_provider_for_model_code(candidate)
    if not provider:
        logging.warning("[LLM Service] Ignoring unknown role model override '%s'.", candidate)
        return None
    return str(provider).upper(), candidate

def generate_text_via_llm(
    provider_name: str,
    prompt: str,
    user_id: Optional[int] = None, # Added user_id for user-specific key fetching
    api_key: Optional[str] = None, # Allow direct API key override
    **kwargs
) -> str:
    """
    Generates text using the specified LLM provider.
    An explicitly passed api_key wins. Otherwise the key for ``user_id``
    follows the same rule as transcription (see _resolve_llm_api_key).

    Args:
        provider_name: The identifier for the LLM provider (e.g., 'gemini', 'openai').
        prompt: The input prompt.
        user_id: Optional ID of the user making the request (for multi-user mode key fetching).
        api_key: Optional direct API key to use, bypassing other fetching logic.
        **kwargs: Additional arguments for the specific LLM client (e.g., model, max_tokens).

    Returns:
        The generated text.

    Raises:
        LlmConfigurationError: If the client cannot be initialized or API key is missing.
        LlmApiError: If the API call fails (includes subclasses like RateLimit, Safety, etc.).
        LlmServiceError: For other service-level errors.
        ValueError: If required arguments are missing (prompt, provider_name).
    """
    logger = get_logger(__name__, user_id=user_id, provider=provider_name, component="LlmService")
    logger.debug("Request received.")

    if not provider_name or not prompt:
        raise ValueError("Provider name and prompt are required.")

    effective_api_key = api_key or _resolve_llm_api_key(provider_name, user_id, kwargs.get('model'))

    # Key and permission lookups may have acquired the current context's pooled
    # connection. Do not hold it while waiting on a remote LLM request.
    close_db()

    try:
        app_config = current_app.config
        llm_client: BaseLLMClient = get_llm_client(provider_name, effective_api_key, app_config)

        generated_text = llm_client.generate_text(prompt, **kwargs)

        logger.info("Text generation successful.")
        
        # Calculate and save cost
        if 'operation_id' in kwargs:
            operation_type = kwargs.get('operation_type')
            cost_logger = get_logger(__name__, **logger.extra, llm_op_id=kwargs.get('operation_id'))
            if not operation_type:
                cost_logger.warning(f"No operation_type provided; skipping cost calculation to avoid pricing error.")
            else:
                try:
                    # Determine the pricing key (prefer the specific model being used)
                    pricing_item_key = kwargs.get('model')
                    if not pricing_item_key:
                        pricing_item_key = getattr(llm_client, 'model_name', None)
                    if not pricing_item_key:
                        if operation_type == 'title_generation':
                            pricing_item_key = current_app.config.get('TITLE_GENERATION_LLM_MODEL')
                        elif operation_type == 'workflow':
                            pricing_item_key = current_app.config.get('WORKFLOW_LLM_MODEL')
                    if not pricing_item_key:
                        pricing_item_key = provider_name

                    price = get_pricing_service_price(item_type=operation_type, item_key=pricing_item_key)
                    if price is not None:
                        # Cost is per execution for LLM operations
                        llm_operation_model.update_llm_operation_cost(kwargs['operation_id'], price)
                        cost_logger.debug(
                            f"Successfully calculated and saved cost: {price} (type={operation_type}, pricing_key={pricing_item_key}, provider={provider_name})"
                        )
                    else:
                        cost_logger.warning(
                            f"No price found for pricing key '{pricing_item_key}' (provider '{provider_name}') and item_type '{operation_type}'. Cost not calculated."
                        )
                except PricingServiceError as e:
                    cost_logger.error(f"Could not calculate or save cost for LLM operation: {e}", exc_info=True)

        return generated_text

    except (LlmConfigurationError, LlmApiError, ValueError) as e:
        logger.error(f"Error during text generation: {e}", exc_info=isinstance(e, LlmApiError))
        raise e
    except Exception as e:
        logger.error(f"Unexpected error during text generation: {e}", exc_info=True)
        raise LlmServiceError(f"An unexpected error occurred during LLM text generation: {e}") from e

# --- Placeholder for other LLM-related functions ---

# def get_chat_completion(...) -> str:
#     """Handles chat completion logic."""
#     # ... get client, call client.chat_completion ...
#     pass

# def get_text_embedding(...) -> List[float]:
#     """Handles embedding generation logic."""
#     # ... get client, call client.get_embedding ...
#     pass

# Example: A function specifically for workflow analysis, which might log to LLMOperation
# This could potentially live here or in workflow_service.py depending on responsibility split.
# For now, let's assume workflow_service.py coordinates this.

# def run_llm_analysis(
#     provider_name: str,
#     api_key: str,
#     prompt: str,
#     input_data: str, # e.g., transcript text
#     operation_type: str, # e.g., 'workflow'
#     user_id: int,
#     transcription_id: Optional[str] = None,
#     prompt_id: Optional[int] = None
# ) -> str:
#     """Runs an LLM analysis task and logs the operation."""
#     log_prefix = f"[SERVICE:LLM:Analysis:{provider_name}]"
#     operation_record_id = None
#     try:
#         # 1. Create initial LLMOperation record
#         operation_record_id = llm_operation_model.create_llm_operation(
#             user_id=user_id,
#             provider=provider_name,
#             operation_type=operation_type,
#             input_text=prompt, # Or maybe combine prompt + input_data?
#             transcription_id=transcription_id,
#             prompt_id=prompt_id,
#             status='processing'
#         )
#         if not operation_record_id:
#             raise LlmServiceError("Failed to create LLM operation log record.")

#         # 2. Get client and generate text
#         # Combine prompt and input_data as needed for the specific LLM
#         full_prompt = f"Prompt: {prompt}\n\nData:\n{input_data}" # Example combination
#         result_text = generate_text_via_llm(provider_name, api_key, full_prompt)

#         # 3. Update LLMOperation record with success
#         llm_operation_model.update_llm_operation_status(
#             operation_id=operation_record_id,
#             status='finished',
#             result=result_text
#         )
#         return result_text

#     except (LlmApiError, LlmServiceError, ValueError) as e:
#         logging.error(f"{log_prefix} LLM analysis failed: {e}")
#         # Update LLMOperation record with error
#         if operation_record_id:
#             llm_operation_model.update_llm_operation_status(
#                 operation_id=operation_record_id,
#                 status='error',
#                 error=str(e)
#             )
#         raise # Re-raise the error for the caller (e.g., workflow_service)
#     except Exception as e:
#         logging.error(f"{log_prefix} Unexpected error during LLM analysis: {e}", exc_info=True)
#         # Update LLMOperation record with error
#         if operation_record_id:
#             llm_operation_model.update_llm_operation_status(
#                 operation_id=operation_record_id,
#                 status='error',
#                 error=f"Unexpected error: {e}"
#             )
#         raise LlmServiceError(f"An unexpected error occurred during LLM analysis: {e}") from e
