import unittest

import card


class Card(unittest.TestCase):
    def test_foreground(self):
        self.assertIn(card.glyph()[2][:3], [bytes.fromhex(v) for v in ("142230", "004080")])

    def test_empty_title(self):
        self.assertEqual(card.title("  "), "Untitled")

    def test_title(self):
        self.assertEqual(card.title("  Field notes  "), "Field notes")
