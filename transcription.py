"""Compatibility shim for the ears limb implementation."""

import sys

from kerstro.ears import transcription as _implementation

sys.modules[__name__] = _implementation
