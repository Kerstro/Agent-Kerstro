"""Compatibility shim for the brain limb implementation."""

import sys

from kerstro.brain import agent as _implementation

sys.modules[__name__] = _implementation
