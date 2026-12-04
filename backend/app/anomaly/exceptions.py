"""Typed errors raised while loading and validating Sentinel artifacts."""


class SentinelArtifactError(Exception):
    """Base class for Sentinel artifact and metadata errors."""


class SentinelArtifactNotFoundError(SentinelArtifactError, FileNotFoundError):
    """The Isolation Forest artifact or its metadata file does not exist."""


class SentinelArtifactCorruptedError(SentinelArtifactError, ValueError):
    """The artifact is empty, truncated, or cannot be deserialized."""


class SentinelArtifactIntegrityError(SentinelArtifactError, ValueError):
    """The SHA-256 digest does not match the recorded metadata value."""


class SentinelMetadataMismatchError(SentinelArtifactError, ValueError):
    """Metadata is invalid or inconsistent with the serialized models."""


class SentinelFeatureSchemaError(SentinelMetadataMismatchError):
    """The seven-channel anomaly feature contract is violated."""


class UnknownMachineError(SentinelArtifactError, KeyError):
    """A reading references a machine with no fitted model."""
