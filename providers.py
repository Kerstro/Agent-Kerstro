"""Compatibility shim for the brain limb implementation."""

import sys

from kerstro.brain import providers as _implementation

sys.modules[__name__] = _implementation
