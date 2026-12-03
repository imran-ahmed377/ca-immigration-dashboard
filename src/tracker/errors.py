"""Exception hierarchy shared by every pipeline module."""


class TrackerError(Exception):
    """Base class for every error the pipeline raises on purpose."""


class ConfigError(TrackerError):
    """The source registry is missing, unreadable, or invalid."""


class FetchError(TrackerError):
    """A source could not be downloaded."""


class ParseError(TrackerError):
    """A source responded, but its content was not in the expected format."""


class ValidationError(TrackerError):
    """An output file does not match its JSON Schema."""
