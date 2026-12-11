class DomainError(Exception):
    """Base class for domain errors."""


class ExchangeRateUnavailableError(DomainError):
    """The provider failed or the currency is not supported."""


class SpendingQueryError(DomainError):
    """Querying spending data failed."""


class AgentError(Exception):
    """Base class for agent errors."""


class LLMRefusalError(AgentError):
    """The model refused the request."""

    def __init__(self, refusal: str) -> None:
        super().__init__(f"The model refused the request: {refusal}")


class InvalidLLMOutputError(AgentError):
    """No tool calls and no parsed final answer."""

    def __init__(self) -> None:
        super().__init__("The model did not return a valid final answer")


class MaxIterationsExceededError(AgentError):
    """The agent exceeded max_tool_iterations."""

    def __init__(self) -> None:
        super().__init__("Maximum tool iterations exceeded")


class LLMProviderError(AgentError):
    """Network or API failure at the LLM provider."""

    def __init__(self) -> None:
        super().__init__("The LLM provider failed")
