class LLMError(RuntimeError):
    """Base class for LLM gateway errors."""


class LLMConfigurationError(LLMError):
    """Raised when a model option or provider is not configured."""


class LLMProviderError(LLMError):
    """Raised when an LLM provider request fails."""


class LLMToolSchemaError(LLMError):
    """Raised when tool definitions cannot be normalized safely."""
