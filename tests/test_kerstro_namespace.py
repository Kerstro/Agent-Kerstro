import unittest

from kerstro import Agent, ToolRegistry
from kerstro.brain import ProviderError
from kerstro.eyes import ScreenTools
from kerstro.hands import DesktopAutomation
from kerstro.rails import ApprovalBroker


class KerstroNamespaceTests(unittest.TestCase):
    def test_limb_exports_are_importable(self):
        for symbol in (Agent, ToolRegistry, ProviderError, ScreenTools, DesktopAutomation, ApprovalBroker):
            self.assertIsNotNone(symbol)


if __name__ == "__main__":
    unittest.main()
