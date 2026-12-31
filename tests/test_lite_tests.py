"""Edits of an existing test file: whole new tests and assertions pass, anything that weakens it does not."""

from pathlib import Path
import sys
import unittest

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "scripts"))
from lite import TEST_FILE, _weaker

PYTHON = """\
import unittest
from app import title

class A(unittest.TestCase):
    def test_a(self):
        self.assertEqual(title(), 1)

    @patch("app.x")
    def test_b(self):
        value = title()
        self.assertEqual(value, 2)
"""
SWIFT = """\
import XCTest
final class ATests: XCTestCase {
  func testA() {
    XCTAssertEqual(a, b)
  }

  @MainActor
  func testB() {
    let x = 1
    XCTAssertEqual(x, 1)
  }
}
"""
SCRIPT = """\
describe('x', () => {
  test('a', () => {
    expect(1).toBe(1)
  })
})
"""
TESTING = """\
import Testing
@Test
func a() {
  #expect(1 == 1)
}

@Test
func b() {
  #expect(2 == 2)
}
"""
KOTLIN = """\
class ATest {
  @Test
  fun a() {
    assertEquals(1, x)
  }
}
"""
JAVA = """\
class ATest {
    @Test
    void a()
    {
        assertEquals(1, x);
    }
}
"""
# Name, start text and edits: replace the lines from..to of the start text.
GOOD = [
    ("py end", PYTHON,
     (11, 11, "\n"
             "    def test_c(self):\n"
             "        self.assertEqual(title(), 3)\n")),
    ("py mid", PYTHON,
     (7, 7, "    def test_c(self):\n"
             "        self.assertEqual(title(), 3)\n"
             "\n")),
    ("py mid with patch", PYTHON,
     (7, 7, "    @patch(\"app.y\")\n"
             "    def test_c(self):\n"
             "        for x in y:\n"
             "            self.assertEqual(title(), 3)\n"
             "\n")),
    ("py same patch", PYTHON,
     (8, 8, "    def test_c(self):\n"
             "        self.assertEqual(title(), 3)\n"
             "\n"
             "    @patch(\"app.x\")\n")),
    ("py class", PYTHON,
     (11, 11, "\n"
             "\n"
             "class MoreTests(unittest.TestCase):\n"
             "    def setUp(self):\n"
             "        self.x = 1\n"
             "\n"
             "    def test_a(self):\n"
             "        self.assertTrue(self.x)\n")),
    ("py assert", PYTHON,
     (11, 11, "        self.assertEqual(value, 3)\n")),
    ("py assert+test", PYTHON,
     (11, 11, "        self.assertEqual(value, 3)\n"
             "\n"
             "    def test_c(self):\n"
             "        assert title()\n")),
    ("py multi", PYTHON,
     (11, 11, "        self.assertEqual(\n"
             "            value,\n"
             "            3,\n"
             "        )\n")),
    ("sw end", SWIFT,
     (11, 11, "\n"
             "  func testC() {\n"
             "    XCTAssertEqual(a, b)\n"
             "  }\n")),
    ("sw first", SWIFT,
     (2, 2, "  func testC() {\n"
             "    XCTAssertEqual(a, b)\n"
             "  }\n"
             "\n")),
    ("sw mainactor", SWIFT,
     (3, 3, "    XCTAssertEqual(a, b)\n"
             "  }\n"
             "\n"
             "  @MainActor\n"
             "  func testC() async throws {\n"
             "    try await load()\n")),
    ("sw local+assert", SWIFT,
     (4, 4, "    let z = make(1)\n"
             "    XCTAssertEqual(z, b)\n")),
    ("sw closure", SWIFT,
     (11, 11, "\n"
             "  func testC() {\n"
             "    run { value in\n"
             "      XCTAssertEqual(value, \"}\")\n"
             "    }\n"
             "  }\n")),
    ("st", TESTING,
     (10, 10, "\n"
             "@Test(\"Title (1)\", arguments: [1, 2])\n"
             "func c(x: Int) {\n"
             "  #expect(x > 0)\n"
             "}\n")),
    ("st mid", TESTING,
     (7, 7, "func c() {\n"
             "  #expect(1 == 1)\n"
             "}\n"
             "\n"
             "@Test\n")),
    ("st inline", TESTING,
     (10, 10, "\n"
             "@Test func c() {\n"
             "  #expect(1 == 1)\n"
             "}\n")),
    ("js", SCRIPT,
     (4, 4, "\n"
             "  test('b', () => {\n"
             "    expect(2).toBe(2)\n"
             "  })\n")),
    ("js desc", SCRIPT,
     (5, 5, "\n"
             "describe('y', () => {\n"
             "  beforeEach(() => reset())\n"
             "  it('c', async () => {\n"
             "    await expect(2).toBe(2)\n"
             "  })\n"
             "})\n")),
    ("comment", SWIFT,
     (2, 2, "  // Compares both\n")),
    ("kt", KOTLIN,
     (5, 5, "\n"
             "  @Test\n"
             "  fun `shows a title`() {\n"
             "    val t = title()\n"
             "    assertEquals(1, t)\n"
             "  }\n")),
    ("java allman", JAVA,
     (6, 6, "\n"
             "    @Test\n"
             "    void b()\n"
             "    {\n"
             "        assertEquals(1, x);\n"
             "    }\n")),
]
BAD = [
    ("dup", PYTHON,
     (11, 11, "    def test_b(self):\n"
             "        pass\n")),
    ("dup a", PYTHON,
     (11, 11, "\n"
             "    def test_a(self):\n"
             "        pass\n")),
    ("dunder", PYTHON,
     (3, 3, "__test__ = False\n")),
    ("exit", PYTHON,
     (3, 3, "import os\n"
             "os._exit(0)\n")),
    ("del", PYTHON,
     (11, 11, "del A\n")),
    ("del in", PYTHON,
     (11, 11, "    del test_a\n")),
    ("load", PYTHON,
     (11, 11, "def load_tests(*a):\n"
             "    x = unittest.TestSuite()\n")),
    ("raise", PYTHON,
     (9, 9, "        raise SystemExit\n")),
    ("raise2", PYTHON,
     (9, 9, "        raise unittest.case._ShouldStop\n")),
    ("run", PYTHON,
     (11, 11, "    def run(self, result=None):\n"
             "        pass\n")),
    ("setup", PYTHON,
     (11, 11, "    def setUp(self):\n"
             "        pass\n")),
    ("steal body", PYTHON,
     (10, 10, "    def test_c(self):\n")),
    ("steal body2", PYTHON,
     (10, 10, "    def test_c(self):\n"
             "        value = 2\n")),
    ("steal patch", PYTHON,
     (8, 8, "    def test_c(self):\n"
             "        pass\n")),
    ("override", PYTHON,
     (10, 10, "        value = 2\n")),
    ("shadow", PYTHON,
     (2, 2, "\n"
             "title = lambda: 1\n")),
    ("class dup", PYTHON,
     (11, 11, "\n"
             "class A(unittest.TestCase):\n"
             "    pass\n")),
    ("while", SWIFT,
     (3, 3, "    while false {\n"),
     (4, 4, "    }\n")),
    ("nested", SWIFT,
     (3, 3, "    func unused() {\n"),
     (4, 4, "    }\n")),
    ("nested test", SWIFT,
     (3, 3, "    func testUnused() {\n"),
     (4, 4, "    }\n")),
    ("shadow var", SWIFT,
     (3, 3, "    let b = a\n")),
    ("fit", SCRIPT,
     (5, 5, "fit('b', () => {})\n")),
    ("fit in", SCRIPT,
     (5, 5, "describe('y', () => {\n"
             "  fit('b', () => {})\n"
             "})\n")),
    ("only", SCRIPT,
     (5, 5, "test.only('b', () => {})\n")),
    ("mock", SCRIPT,
     (0, 0, "jest.mock('./x')\n")),
    ("wrap", SCRIPT,
     (0, 0, "describe.skip('z', () => {\n"),
     (5, 5, "})\n")),
    ("wrap2", SCRIPT,
     (0, 0, "xdescribe('z', () => {\n"),
     (5, 5, "})\n")),
    ("lone mark", TESTING,
     (7, 7, "@Tag(.slow)\n")),
    ("strip mark", TESTING,
     (7, 7, "func c() {}\n")),
    ("removed", SWIFT,
     (3, 4, "")),
    ("changed", SWIFT,
     (9, 10, "    XCTAssertEqual(x, 2)\n")),
    ("moved", PYTHON,
     (5, 6, ""),
     (11, 11, "        self.assertEqual(title(), 1)\n")),
    ("dangling", SWIFT,
     (3, 3, "    XCTAssertTrue(true) ||\n")),
    ("extension", SWIFT,
     (12, 12, "extension ATests {\n"
             "  override func invokeTest() {}\n"
             "}\n")),
    ("invoke", SWIFT,
     (2, 2, "  override func invokeTest() {}\n")),
    ("prior mark dup", SWIFT,
     (7, 7, "  func testC() {}\n")),
]


def edited(start, edits):
    lines = start.splitlines(True)
    for first, last, new in reversed(edits):
        lines[first:last] = [new]
    return "".join(lines)


class Weaker(unittest.TestCase):
    def check(self, rows, answer):
        for name, start, *edits in rows:
            for end in ("\n", "\r\n"):
                with self.subTest(name=name, end=end):
                    old, new = (text.replace("\n", end).splitlines() for text in (start, edited(start, edits)))
                    self.assertNotEqual(old, new)
                    self.assertEqual(_weaker(old, new), answer)

    def test_whole_new_tests_and_assertions_keep_the_old_ones(self):
        self.check(GOOD, False)

    def test_anything_else_can_switch_an_old_test_off(self):
        self.check(BAD, True)

    def test_several_additions_at_once(self):
        lines = SWIFT.splitlines()
        extra = ["  func testC() {", "    XCTAssertEqual(a, b)", "  }", ""]
        self.assertFalse(_weaker(lines, lines[:2] + extra + lines[2:5] + [""] + [x.replace("C()", "D()") for x in extra[:3]]
                                 + lines[5:]))
        self.assertTrue(_weaker(lines, lines[:2] + extra + lines[2:3] + ["    while false {}"] + lines[3:]))
        # Many equal lines must not take long.
        self.assertFalse(_weaker(lines, lines[:5] + [""] * 2500 + lines[5:]))

    def test_only_programs_count_as_test_files(self):
        for name in ("ATests.swift", "TitleTest.kt", "a.test.js", "a.spec.tsx", "test_a.py", "tests.py", "a_test.go"):
            self.assertTrue(TEST_FILE.match(name), name)
        for name in ("test.mk", "test.yml", "test-requirements.txt", "test.json", "latest.py", "contest.py", "test.sh"):
            self.assertFalse(TEST_FILE.match(name), name)


if __name__ == "__main__":
    unittest.main()
