"""Compatibility shim for the mouth limb implementation."""

import sys

from kerstro.mouth import voice as _implementation

sys.modules[__name__] = _implementation
