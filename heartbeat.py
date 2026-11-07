"""Compatibility shim for the legs limb implementation."""

import sys

from kerstro.legs import heartbeat as _implementation

sys.modules[__name__] = _implementation
