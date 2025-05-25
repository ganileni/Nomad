"""
Custom exceptions for the Nomad agent.
"""


class NomadError(Exception):
    """Base exception for Nomad agent errors."""

    pass


class GameError(NomadError):
    """Exception raised when game operations fail."""

    pass


class ModelError(NomadError):
    """Exception raised when AI model operations fail."""

    pass


class AgentError(NomadError):
    """Exception raised when agent operations fail."""

    pass


class ConfigurationError(NomadError):
    """Exception raised when configuration is invalid."""

    pass


class SessionError(NomadError):
    """Exception raised when session operations fail."""

    pass
