"""Typed errors raised while loading and validating inference artifacts."""


class ArtifactError(Exception):
    """Base class for model artifact loading errors."""


class ArtifactNotFoundError(ArtifactError, FileNotFoundError):
    """The requested artifact or metadata file does not exist."""


class ArtifactCorruptedError(ArtifactError, ValueError):
    """The artifact is empty, truncated, or cannot be deserialized."""


class ArtifactMetadataMismatchError(ArtifactError, ValueError):
    """Metadata is missing, invalid, or does not match the artifact."""


class InvalidFeatureSchemaError(ArtifactError, ValueError):
    """The feature contract is invalid or does not match the model schema."""
