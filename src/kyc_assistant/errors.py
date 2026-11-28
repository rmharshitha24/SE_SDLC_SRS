class GenerationError(RuntimeError):
    """A user-facing generation step failed without producing a usable result."""


class TruncatedOutput(GenerationError):
    """The model stopped because it reached its configured output-token limit."""

