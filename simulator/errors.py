"""Domain-specific simulator exceptions."""


class SimulatorError(Exception):
    """Base class for expected simulator failures."""


class ConfigurationError(SimulatorError):
    """Raised when simulator configuration is invalid."""


class SchemaValidationError(SimulatorError):
    """Raised when an event does not satisfy the supported schema."""
