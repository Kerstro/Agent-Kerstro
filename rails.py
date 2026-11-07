"""Compatibility shim for the skin limb implementation."""

import sys

from kerstro.skin import rails as _implementation

sys.modules[__name__] = _implementation
