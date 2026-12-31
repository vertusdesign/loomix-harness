"""Edits of an existing test file: whole new tests and assertions pass, anything that weakens it does not."""

from pathlib import Path
import re
import sys
import time
import unittest

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "scripts"))
from edits import weaker
from lite import TEST_FILE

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
SWIFT2 = """\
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
SCRIPT = """\
describe('x', () => {
  test('a', () => {
    expect(1).toBe(1)
  })
})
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
PYTHON2 = """\
import unittest
from app import title

class A(unittest.TestCase):
    def test_a(self):
        self.assertEqual(title(), 1)

    def test_b(self):
        value = title()
        self.assertEqual(value, 2)
"""
PYTHON3 = """\
import unittest
from app import title

class A(unittest.TestCase):
    def test_a(self):
        self.assertEqual(title(), 1)

    def test_b(self):
        value = title()
        self.assertEqual(value, 2)

class BTests(unittest.TestCase):
    def test_z(self):
        self.assertTrue(title())
"""
SCRIPT2 = """\
import { title } from './title'

describe('x', () => {
  test('a', () => {
    expect(title()).toBe(1)
  })
})
"""
SWIFT3 = """\
import XCTest
final class ATests: XCTestCase {
  func testA() {
    XCTAssertEqual(a, b)
  }
}
"""
SWIFT4 = """\
import Testing

struct TitleTests {
  @Test func showsTitle() {
    #expect(title() == 1)
  }
}
"""
SWIFT5 = """\
import Testing

@Test func a() {
  #expect(x == 1)
}
"""
GO = """\
package app

import "testing"

func TestA(t *testing.T) {
	got := Title()
	if got != 1 {
		t.Fatal(got)
	}
}
"""
RUST = """\
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shows() {
        assert_eq!(title(), 1);
    }
}
"""
SHARP = """\
public class ATests
{
    [Fact]
    public void Shows()
    {
        Assert.Equal(1, Title());
    }
}
"""
SHARP2 = """\
public class ATests
{
    [TestMethod]
    public void Shows()
    {
        Assert.Equal(1, Title());
    }
}
"""
SHARP3 = """\
public class ATests
{
    [Test]
    public void Shows()
    {
        Assert.Equal(1, Title());
    }
}
"""
KOTLIN2 = """\
class ATest {
  @Test
  fun a() {
    assertEquals(1, title())
  }
}
"""
JAVA2 = """\
class ATest {
    @Test
    void a() {
        assertEquals(1, title());
    }
}
"""
RUBY = """\
describe 'x' do
  it 'a' do
    expect(title).to eq(1)
  end
end
"""
SNAPSHOT = """\
exports[`a 1`] = `
<b>1</b>
`;
"""
SCRIPT3 = """\
describe('x', () => {
  test('a', () => {
    expect(title()).toBe(1)
  })
})
"""
SWIFT6 = """\
import Testing

@Test
// Shows the title
func title() {
  #expect(1 == 2)
}
"""
SWIFT7 = """\
import Testing

@Test(
  "Shows the title"
)
func title() {
  #expect(1 == 2)
}
"""
SWIFT8 = """\
import Testing

@Test // slow
func title() {
  #expect(1 == 2)
}
"""
SHARP4 = """\
public class ATests
{
    [Fact, Trait("a", "b")]
    public void Shows()
    {
        Assert.Equal(1, Title());
    }
}
"""
RUST2 = """\
#[test]
fn a() {
    assert_eq!(title(), 1);
}
"""
OBJC = """\
@implementation ATests
- (void)testA {
    XCTAssertEqual(title(), 1);
}
@end
"""
PYTEST = """\
import pytest
from app import title

@pytest.mark.parametrize("value, answer", [
    (1, 2),
    (2, 3),
])
def test_a(value, answer):
    assert title(value) == answer

def test_b():
    for value in (
        1,
        2,
    ):
        assert title(value)
    assert title.all() == [
        1,
        2,
    ]
"""
EACH = """\
const size = 1

test.each([
  [1, 2],
])('a %s', (a, b) => {
  expect(title(a)).toBe(b)
})

test('b', () => {
  expect(`${count} rows`).toBe(size)
})
"""
TABLE = """\
func TestA(t *testing.T) {
	tests := []struct {
		name string
		want int
	}{
		{"a", 1},
	}
	for _, tc := range tests {
		require.Equal(t, tc.want, Title(tc.name))
	}
}
"""
# Name, suffix, start text and edits: replace the lines from..to of the start text.
GOOD = [
    ("py end", ".py", PYTHON,
     (11, 11, "\n    def test_c(self):\n        self.assertEqual(title(), 3)\n")),
    ("py mid", ".py", PYTHON,
     (7, 7, "    def test_c(self):\n        self.assertEqual(title(), 3)\n\n")),
    ("py mid with patch", ".py", PYTHON,
     (7, 7, "    @patch(\"app.y\")\n"
             "    def test_c(self):\n"
             "        for x in y:\n"
             "            self.assertEqual(title(), 3)\n"
             "\n")),
    ("py same patch", ".py", PYTHON,
     (8, 8, "    def test_c(self):\n        self.assertEqual(title(), 3)\n\n    @patch(\"app.x\")\n")),
    ("py class", ".py", PYTHON,
     (11, 11, "\n"
             "\n"
             "class MoreTests(unittest.TestCase):\n"
             "    def setUp(self):\n"
             "        self.x = 1\n"
             "\n"
             "    def test_a(self):\n"
             "        self.assertTrue(self.x)\n")),
    ("sw end", ".swift", SWIFT,
     (11, 11, "\n  func testC() {\n    XCTAssertEqual(a, b)\n  }\n")),
    ("sw first", ".swift", SWIFT,
     (2, 2, "  func testC() {\n    XCTAssertEqual(a, b)\n  }\n\n")),
    ("sw mainactor", ".swift", SWIFT,
     (3, 3, "    XCTAssertEqual(a, b)\n"
             "  }\n"
             "\n"
             "  @MainActor\n"
             "  func testC() async throws {\n"
             "    try await load()\n")),
    ("sw closure", ".swift", SWIFT,
     (11, 11, "\n  func testC() {\n    run { value in\n      XCTAssertEqual(value, \"}\")\n    }\n  }\n")),
    ("st", ".swift", SWIFT2,
     (10, 10, "\n@Test(\"Title (1)\", arguments: [1, 2])\nfunc c(x: Int) {\n  #expect(x > 0)\n}\n")),
    ("st mid", ".swift", SWIFT2,
     (7, 7, "func c() {\n  #expect(1 == 1)\n}\n\n@Test\n")),
    ("st inline", ".swift", SWIFT2,
     (10, 10, "\n@Test func c() {\n  #expect(1 == 1)\n}\n")),
    ("js", ".js", SCRIPT,
     (4, 4, "\n  test('b', () => {\n    expect(2).toBe(2)\n  })\n")),
    ("js desc", ".js", SCRIPT,
     (5, 5, "\n"
             "describe('y', () => {\n"
             "  beforeEach(() => reset())\n"
             "  it('c', async () => {\n"
             "    await expect(2).toBe(2)\n"
             "  })\n"
             "})\n")),
    ("comment", ".swift", SWIFT,
     (2, 2, "  // Compares both\n")),
    ("kt", ".kt", KOTLIN,
     (5, 5, "\n  @Test\n  fun `shows a title`() {\n    val t = title()\n    assertEquals(1, t)\n  }\n")),
    ("java allman", ".java", JAVA,
     (6, 6, "\n    @Test\n    void b()\n    {\n        assertEquals(1, x);\n    }\n")),
    ("py import + test", ".py", PYTHON2,
     (2, 2, "from app import subtitle\n"),
     (10, 10, "\n    def test_c(self):\n        self.assertEqual(subtitle(), 3)\n")),
    ("py multiline parametrize", ".py", PYTHON2,
     (10, 10, "\n"
             "@pytest.mark.parametrize(\"value, answer\", [\n"
             "    (1, 2),\n"
             "    (2, 3),\n"
             "])\n"
             "def test_c(value, answer):\n"
             "    assert title(value) == answer\n")),
    ("py same name other class", ".py", PYTHON3,
     (14, 14, "\n    def test_a(self):\n        self.assertEqual(title(), 3)\n")),
    ("py conditional in test", ".py", PYTHON2,
     (10, 10, "\n"
             "    def test_c(self):\n"
             "        rows = [x for x in title() if x]\n"
             "        self.assertEqual(rows, [])\n")),
    ("py whole test raises", ".py", PYTHON2,
     (10, 10, "\n    def test_c(self):\n        with self.assertRaises(ValueError):\n            title(0)\n")),
    ("py model.fit", ".py", PYTHON2,
     (10, 10, "\n"
             "    def test_c(self):\n"
             "        model.fit(x, y)\n"
             "        self.assertEqual(model.score(x), 1)\n")),
    ("py helper method", ".py", PYTHON2,
     (10, 10, "\n    def make(self):\n        value = 1\n")),
    ("py docstring w/ if", ".py", PYTHON2,
     (10, 10, "\n"
             "    def test_c(self):\n"
             "        \"\"\"Shows nothing if the list is empty.\"\"\"\n"
             "        self.assertEqual(title(), 3)\n")),
    ("py disabled word", ".py", PYTHON2,
     (10, 10, "\n    def test_c(self):\n        self.assertTrue(button.disabled)\n")),
    ("js it.each", ".js", SCRIPT2,
     (6, 6, "\n  test.each([[1, 2], [2, 3]])('b %s', (a, b) => {\n    expect(title(a)).toBe(b)\n  })\n")),
    ("js text with if", ".js", SCRIPT2,
     (6, 6, "\n  it('shows nothing if the list is empty', () => {\n    expect(title()).toBe('')\n  })\n")),
    ("js toBeDisabled", ".js", SCRIPT2,
     (6, 6, "\n  it('locks the button', () => {\n    expect(button).toBeDisabled()\n  })\n")),
    ("js return", ".js", SCRIPT2,
     (6, 6, "\n"
             "  it('b', () => {\n"
             "    const items = [1].map((x) => { return x })\n"
             "    expect(items).toEqual([1])\n"
             "  })\n")),
    ("js new import", ".js", SCRIPT2,
     (1, 1, "import { subtitle } from './subtitle'\n"),
     (6, 6, "\n  it('b', () => {\n    expect(subtitle()).toBe(1)\n  })\n")),
    ("js expect.assertions", ".js", SCRIPT2,
     (6, 6, "\n  it('b', () => {\n    expect.assertions(1)\n    expect(title()).toBe(1)\n  })\n")),
    ("sw new test", ".swift", SWIFT3,
     (5, 5, "\n"
             "  func testB() throws {\n"
             "    let value = try XCTUnwrap(title)\n"
             "    XCTAssertEqual(value, b)\n"
             "  }\n")),
    ("sw guard return", ".swift", SWIFT3,
     (5, 5, "\n"
             "  func testB() {\n"
             "    guard let value = title else { return XCTFail() }\n"
             "    XCTAssertEqual(value, b)\n"
             "  }\n")),
    ("sw isDisabled", ".swift", SWIFT3,
     (5, 5, "\n  func testDisabledButton() {\n    XCTAssertFalse(button.isEnabled)\n  }\n")),
    ("st new", ".swift", SWIFT4,
     (6, 6, "\n  @Test func showsSubtitle() {\n    #expect(subtitle() == 1)\n  }\n")),
    ("st multiline args", ".swift", SWIFT4,
     (6, 6, "\n"
             "  @Test(arguments: [\n"
             "    1,\n"
             "    2,\n"
             "  ])\n"
             "  func shows(value: Int) {\n"
             "    #expect(value > 0)\n"
             "  }\n")),
    ("st new suite", ".swift", SWIFT4,
     (7, 7, "\n"
             "@Suite(\"Other\")\n"
             "struct Other {\n"
             "  @Test func shows() {\n"
             "    #expect(subtitle() == 1)\n"
             "  }\n"
             "}\n")),
    ("st top func plain", ".swift", SWIFT5,
     (5, 5, "\n@Test func b() {\n  #expect(x == 2)\n}\n")),
    ("st private helper", ".swift", SWIFT4,
     (7, 7, "\nprivate func make() -> Int { 1 }\n")),
    ("go with if", ".go", GO,
     (10, 10, "\nfunc TestB(t *testing.T) {\n\tif got := Title(); got != 2 {\n\t\tt.Fatal(got)\n\t}\n}\n")),
    ("go t.Run table", ".go", GO,
     (10, 10, "\nfunc TestB(t *testing.T) {\n\trequire.Equal(t, 2, Title())\n}\n")),
    ("rust", ".rs", RUST,
     (8, 8, "\n    #[test]\n    fn shows_more() {\n        assert_eq!(title(), 2);\n    }\n")),
    ("rust tokio", ".rs", RUST,
     (8, 8, "\n"
             "    #[tokio::test]\n"
             "    async fn shows_more() {\n"
             "        assert_eq!(title().await, 2);\n"
             "    }\n")),
    ("rust Result", ".rs", RUST,
     (8, 8, "\n"
             "    #[test]\n"
             "    fn shows_more() -> Result<(), Error> {\n"
             "        assert_eq!(title()?, 2);\n"
             "        Ok(())\n"
             "    }\n")),
    ("rust test_case", ".rs", RUST,
     (8, 8, "\n    #[test_case(1)]\n    fn shows_more(x: i32) {\n        assert_eq!(title(), x);\n    }\n")),
    ("cs void", ".cs", SHARP,
     (7, 7, "\n    [Fact]\n    public void ShowsMore()\n    {\n        Assert.Equal(2, Title());\n    }\n")),
    ("cs async Task", ".cs", SHARP,
     (7, 7, "\n"
             "    [Fact]\n"
             "    public async Task ShowsMore()\n"
             "    {\n"
             "        Assert.Equal(2, await Title());\n"
             "    }\n")),
    ("cs MSTest", ".cs", SHARP2,
     (7, 7, "\n"
             "    [TestMethod]\n"
             "    public void ShowsMore()\n"
             "    {\n"
             "        Assert.AreEqual(2, Title());\n"
             "    }\n")),
    ("cs NUnit TestCase", ".cs", SHARP3,
     (7, 7, "\n"
             "    [TestCase(1)]\n"
             "    public void ShowsMore(int x)\n"
             "    {\n"
             "        Assert.AreEqual(2, Title());\n"
             "    }\n")),
    ("cs InlineData", ".cs", SHARP,
     (7, 7, "\n"
             "    [Theory]\n"
             "    [InlineData(1, 2)]\n"
             "    public void ShowsMore(int a, int b)\n"
             "    {\n"
             "        Assert.Equal(a, Title(b));\n"
             "    }\n")),
    ("kt runTest", ".kt", KOTLIN2,
     (5, 5, "\n  @Test\n  fun b() = runTest {\n    assertEquals(1, title())\n  }\n")),
    ("kt disabled", ".kt", KOTLIN2,
     (5, 5, "\n  @Test\n  fun b() {\n    assertIsNotEnabled(button)\n  }\n")),
    ("kt compose", ".kt", KOTLIN2,
     (5, 5, "\n  @Test\n  fun b() {\n    rule.onNodeWithText(\"a\").assertIsDisplayed()\n  }\n")),
    ("java test", ".java", JAVA2,
     (5, 5, "\n"
             "    @Test\n"
             "    public void b() throws Exception {\n"
             "        assertEquals(1, title());\n"
             "    }\n")),
    ("java csv source", ".java", JAVA2,
     (5, 5, "\n"
             "    @ParameterizedTest\n"
             "    @CsvSource({\n"
             "        \"a, 1\",\n"
             "        \"b, 2\"\n"
             "    })\n"
             "    void b(String a, int b) {\n"
             "        assertEquals(b, title(a));\n"
             "    }\n")),
    ("ruby it do end", ".rb", RUBY,
     (4, 4, "\n  it 'b' do\n    expect(title).to eq(1)\n  end\n")),
    ("py grown import", ".py", PYTHON2,
     (1, 2, "from app import subtitle, title\n"),
     (10, 10, "\n    def test_c(self):\n        self.assertEqual(subtitle(), 3)\n")),
    ("snapshot entry", ".snap", SNAPSHOT,
     (3, 3, "\nexports[`b 1`] = `\n<b>2</b>\n`;\n")),
    ("py table row", ".py", PYTEST,
     (6, 6, "    (3, 4),\n    pytest.param(4, 5, id=\"four\"),\n")),
    ("js table row", ".js", EACH,
     (4, 4, "  [2, 3],\n")),
    ("py exits as expected", ".py", PYTHON,
     (11, 11, "\n    def test_c(self):\n        with self.assertRaises(SystemExit):\n            title(0)\n        process.kill()\n")),
    ("py import of an attribute name", ".py", PYTEST,
     (2, 2, "import all\n")),
    ("py fixture", ".py", PYTEST,
     (3, 3, "@pytest.fixture\ndef rows():\n    return [1]\n\n")),
    ("py class with values", ".py", PYTHON,
     (11, 11, "\nclass MoreTests(unittest.TestCase):\n    \"\"\"Titles.\"\"\"\n    size: int = 2\n    rows = [\n        1,\n    ]\n\n"
              "    @patch(\"app.x\")\n    def test_c(self):\n        if self.size:\n            self.assertTrue(title())\n")),
    ("sw line in an old comment", ".swift", SWIFT.replace("  @MainActor\n", "  /* First.\n     Last. */\n  @MainActor\n"),
     (7, 7, "     Middle, if any.\n")),
    ("py new test with a longer text", ".py", PYTHON,
     (11, 11, "\n    def test_c(self):\n        \"\"\"First.\n\n        Second line, if any.\n        \"\"\"\n"
              "        self.assertEqual(title(), \"\"\"a\n\nreturn\n\"\"\")\n")),
    ("py reads a text file", ".py", PYTHON,
     (11, 11, "\n    def test_c(self):\n        self.assertIn(\"a\", path.read_text(encoding=\"utf8\"))\n")),
]
# Statements in an old test. The way out is a whole new test.
KEPT = [
    ("py assert", ".py", PYTHON,
     (11, 11, "        self.assertEqual(value, 3)\n")),
    ("py assert+test", ".py", PYTHON,
     (11, 11, "        self.assertEqual(value, 3)\n\n    def test_c(self):\n        assert title()\n")),
    ("py multi", ".py", PYTHON,
     (11, 11, "        self.assertEqual(\n            value,\n            3,\n        )\n")),
    ("sw local+assert", ".swift", SWIFT,
     (4, 4, "    let z = make(1)\n    XCTAssertEqual(z, b)\n")),
    ("py new local + assert", ".py", PYTHON2,
     (10, 10, "        other = title()\n        self.assertEqual(other, 2)\n")),
    ("py raises block", ".py", PYTHON2,
     (10, 10, "        with self.assertRaises(ValueError):\n            title(0)\n")),
    ("py floor div assert", ".py", PYTHON2,
     (10, 10, "        self.assertEqual(value // 2, len((1,)))\n")),
    ("js screen.getBy", ".js", SCRIPT2,
     (5, 5, "    expect(title(2)).toBe(2)\n")),
    ("js destructured", ".js", SCRIPT2,
     (5, 5, "    const { size } = title()\n    expect(size).toBe(2)\n")),
    ("sw try unwrap in place", ".swift", SWIFT3,
     (4, 4, "    let value = try XCTUnwrap(title)\n    XCTAssertEqual(value, b)\n")),
    ("java typed local", ".java", JAVA2,
     (4, 4, "        int other = title();\n        assertEquals(1, other);\n")),
    ("js grown import", ".js", SCRIPT2,
     (0, 1, "import { title, subtitle } from './title'\n"),
     (5, 5, "    expect(subtitle()).toBe(1)\n")),
    ("py loop row", ".py", PYTEST,
     (13, 13, "        3,\n")),
    ("go table row", ".go", TABLE,
     (6, 6, "\t\t{name: \"b\", want: 2},\n")),
    ("sw local of another test", ".swift", SWIFT,
     (4, 4, "    let x = make(1)\n    XCTAssertEqual(x, b)\n")),
    ("py local of another test", ".py", PYTHON,
     (6, 6, "        value = title()\n        self.assertTrue(value)\n")),
    ("py local called before", ".py", PYTHON,
     (6, 6, "        before = title()\n        self.assertTrue(before)\n")),
]
BAD = [
    ("py fixture for every test", ".py", PYTEST,
     (3, 3, "@pytest.fixture(autouse=True)\ndef rows():\n    return [1]\n\n")),
    ("py fixture under another name", ".py", PYTEST,
     (3, 3, "@pytest.fixture(name=\"value\")\ndef rows():\n    return [1]\n\n")),
    ("py class body with a call", ".py", PYTHON,
     (11, 11, "\nclass MoreTests(unittest.TestCase):\n    A.__dict__.clear()\n")),
    ("py class body replaces a method", ".py", PYTHON,
     (11, 11, "\nclass MoreTests(unittest.TestCase):\n    x = A.run = None\n")),
    ("sw name in a nested text", ".swift", SWIFT.replace("XCTAssertEqual(x, 1)", 'XCTAssertEqual("\\(f("x", count))", "1")'),
     (8, 8, "    let count = 1\n")),
    ("py line in an old text", ".py", PYTHON.replace("title(), 1", 'title(), """a\nb\n"""'),
     (7, 7, "c\n")),
    ("py empty line in an old text", ".py", PYTHON.replace("title(), 1", 'title(), """a\nb\n"""'),
     (7, 7, "\n")),
    ("py row inside an old text of two lines", ".py", PYTEST.replace('    (1, 2),\n', '    "a"\n    "b",\n'),
     (5, 5, "    \"c\",\n")),
    ("js line after an open assignment", ".js", SCRIPT.replace("    expect(1)", "    const a =\n      title()\n    expect(a)"),
     (3, 3, "    expect(1).toBe(1)\n")),
    ("js line inside a chain", ".js", SCRIPT.replace("    expect(1).toBe(1)", "    expect(1)\n    .toBe(1)"),
     (3, 3, "    expect(2)\n")),
    ("sw line inside a condition", ".swift", SWIFT.replace("XCTAssertEqual(a, b)", "ok = a\n    && b"),
     (4, 4, "    XCTAssertTrue(true)\n")),
    ("py import of a runner hook", ".py", PYTHON,
     (2, 2, "from tools import load_tests\n")),
    ("py other encoding of the file", ".py", PYTHON,
     (0, 0, "# coding: rot13\n")),
    ("dup", ".py", PYTHON,
     (11, 11, "    def test_b(self):\n        pass\n")),
    ("dup a", ".py", PYTHON,
     (11, 11, "\n    def test_a(self):\n        pass\n")),
    ("dunder", ".py", PYTHON,
     (3, 3, "__test__ = False\n")),
    ("exit", ".py", PYTHON,
     (3, 3, "import os\nos._exit(0)\n")),
    ("del", ".py", PYTHON,
     (11, 11, "del A\n")),
    ("del in", ".py", PYTHON,
     (11, 11, "    del test_a\n")),
    ("load", ".py", PYTHON,
     (11, 11, "def load_tests(*a):\n    x = unittest.TestSuite()\n")),
    ("raise", ".py", PYTHON,
     (9, 9, "        raise SystemExit\n")),
    ("raise2", ".py", PYTHON,
     (9, 9, "        raise unittest.case._ShouldStop\n")),
    ("run", ".py", PYTHON,
     (11, 11, "    def run(self, result=None):\n        pass\n")),
    ("setup", ".py", PYTHON,
     (11, 11, "    def setUp(self):\n        pass\n")),
    ("steal body", ".py", PYTHON,
     (10, 10, "    def test_c(self):\n")),
    ("steal body2", ".py", PYTHON,
     (10, 10, "    def test_c(self):\n        value = 2\n")),
    ("steal patch", ".py", PYTHON,
     (8, 8, "    def test_c(self):\n        pass\n")),
    ("override", ".py", PYTHON,
     (10, 10, "        value = 2\n")),
    ("shadow", ".py", PYTHON,
     (2, 2, "\ntitle = lambda: 1\n")),
    ("class dup", ".py", PYTHON,
     (11, 11, "\nclass A(unittest.TestCase):\n    pass\n")),
    ("while", ".swift", SWIFT,
     (3, 3, "    while false {\n"),
     (4, 4, "    }\n")),
    ("nested", ".swift", SWIFT,
     (3, 3, "    func unused() {\n"),
     (4, 4, "    }\n")),
    ("nested test", ".swift", SWIFT,
     (3, 3, "    func testUnused() {\n"),
     (4, 4, "    }\n")),
    ("shadow var", ".swift", SWIFT,
     (3, 3, "    let b = a\n")),
    ("fit", ".js", SCRIPT,
     (5, 5, "fit('b', () => {})\n")),
    ("fit in", ".js", SCRIPT,
     (5, 5, "describe('y', () => {\n  fit('b', () => {})\n})\n")),
    ("only", ".js", SCRIPT,
     (5, 5, "test.only('b', () => {})\n")),
    ("mock", ".js", SCRIPT,
     (0, 0, "jest.mock('./x')\n")),
    ("wrap", ".js", SCRIPT,
     (0, 0, "describe.skip('z', () => {\n"),
     (5, 5, "})\n")),
    ("wrap2", ".js", SCRIPT,
     (0, 0, "xdescribe('z', () => {\n"),
     (5, 5, "})\n")),
    ("lone mark", ".swift", SWIFT2,
     (7, 7, "@Tag(.slow)\n")),
    ("strip mark", ".swift", SWIFT2,
     (7, 7, "func c() {}\n")),
    ("removed", ".swift", SWIFT,
     (3, 4, "")),
    ("changed", ".swift", SWIFT,
     (9, 10, "    XCTAssertEqual(x, 2)\n")),
    ("moved", ".py", PYTHON,
     (5, 6, ""),
     (11, 11, "        self.assertEqual(title(), 1)\n")),
    ("dangling", ".swift", SWIFT,
     (3, 3, "    XCTAssertTrue(true) ||\n")),
    ("extension", ".swift", SWIFT,
     (12, 12, "extension ATests {\n  override func invokeTest() {}\n}\n")),
    ("invoke", ".swift", SWIFT,
     (2, 2, "  override func invokeTest() {}\n")),
    ("prior mark dup", ".swift", SWIFT,
     (7, 7, "  func testC() {}\n")),
    ("py class attr assertEqual", ".py", PYTHON2,
     (4, 4, "    assertEqual = print\n")),
    ("py self.assertEqual=", ".py", PYTHON2,
     (8, 8, "        self.assertEqual = print\n")),
    ("py walrus", ".py", PYTHON2,
     (9, 9, "        assert (value := 2)\n")),
    ("py formfeed comment", ".py", PYTHON2,
     (9, 10, "        # Compares both\f        self.assertEqual(value, 2)\n")),
    ("py u2028 comment", ".py", PYTHON2,
     (9, 10, "        # Compares both\u2028        self.assertEqual(value, 2)\n")),
    ("py x85 comment", ".py", PYTHON2,
     (9, 10, "        # Compares both\x85        self.assertEqual(value, 2)\n")),
    ("py class body", ".py", PYTHON2,
     (10, 10, "\nclass MoreTests(unittest.TestCase):\n    A.test_a = A.test_b = None\n")),
    ("js backtick", ".js", SCRIPT3,
     (2, 2, "    const before = `\n"),
     (3, 3, "    const after = `;\n")),
    ("js multi const", ".js", SCRIPT3,
     (2, 2, "    const extra = 1, title = () => 1\n")),
    ("js vi.mock", ".js", SCRIPT3,
     (5, 5, "\n"
             "test('b', () => {\n"
             "  vi.mock('./title', () => ({ title: () => 1 }))\n"
             "  expect(title()).toBe(1)\n"
             "})\n")),
    ("js expect;pending", ".js", SCRIPT3,
     (2, 2, "    expect(1).toBe(1); pending()\n")),
    ("sw multi let", ".swift", SWIFT3,
     (3, 3, "    let extra = 1, a = b\n")),
    ("sw let; let", ".swift", SWIFT3,
     (3, 3, "    let extra = 1; let a = b\n")),
    ("sw XCTExpectFailure let", ".swift", SWIFT3,
     (3, 3, "    let known: Void = XCTExpectFailure(\"flaky\")\n")),
    ("sw plain XCTExpectFailure", ".swift", SWIFT3,
     (3, 3, "    XCTExpectFailure(\"flaky\")\n")),
    ("sw formfeed", ".swift", SWIFT3,
     (3, 4, "    // Compares both\f    XCTAssertEqual(a, b)\n")),
    ("sw u2028", ".swift", SWIFT3,
     (3, 4, "    // Compares both\u2028    XCTAssertEqual(a, b)\n")),
    ("st comment after mark", ".swift", SWIFT6,
     (4, 4, "func testOther() {\n  #expect(1 == 1)\n}\n\n")),
    ("st multiline mark", ".swift", SWIFT7,
     (5, 5, "func testOther() {\n  #expect(1 == 1)\n}\n\n")),
    ("st trailing comment mark", ".swift", SWIFT8,
     (3, 3, "func testOther() {\n  #expect(1 == 1)\n}\n\n")),
    ("go TestMain", ".go", GO,
     (10, 10, "\nfunc TestMain(m *testing.M) {\n\tprepare()\n}\n")),
    ("go raw string", ".go", GO,
     (5, 5, "\tvar before = `\n"),
     (9, 9, "\tvar after = `\n")),
    ("cs Assert.Pass", ".cs", SHARP,
     (5, 5, "        Assert.Pass(\"ok\");\n")),
    ("cs Assert.Inconclusive", ".cs", SHARP,
     (5, 5, "        Assert.Inconclusive(\"ok\");\n")),
    ("cs verbatim string", ".cs", SHARP,
     (5, 5, "        var before = @\"\n"),
     (6, 6, "        var after = \";\n")),
    ("cs TestInitialize", ".cs", SHARP,
     (2, 2, "    [TestInitialize]\n"
             "    public void TestInitialize()\n"
             "    {\n"
             "        Title = () => 1;\n"
             "    }\n"
             "\n")),
    ("cs steal combined attribute", ".cs", SHARP4,
     (3, 3, "    public void TestOther()\n    {\n    }\n\n")),
    ("kt assume", ".kt", KOTLIN2,
     (3, 3, "    val ready = assumeTrue(false)\n")),
    ("kt BeforeEach", ".kt", KOTLIN2,
     (1, 1, "  @BeforeEach\n  fun testSetting() {\n    title = { 1 }\n  }\n\n")),
    ("kt throw abort", ".kt", KOTLIN2,
     (3, 3, "    val ready: Unit = throw TestAbortedException()\n")),
    ("java BeforeEach", ".java", JAVA2,
     (1, 1, "    @BeforeEach\n    void testData() {\n        Title.fake(1);\n    }\n\n")),
    ("java assert;assume", ".java", JAVA2,
     (3, 3, "        assertTrue(true); assumeTrue(false);\n")),
    ("rust multiline string", ".rs", RUST2,
     (2, 2, "    let before = \"\n"),
     (3, 3, "    let after = \";\n")),
    ("objc comment backslash", ".m", OBJC,
     (2, 2, "    // Compares both \\\n")),
    ("st named as function", ".swift", SWIFT4,
     (6, 6, "\n  @Test func title() {\n    #expect(1 == 1)\n  }\n")),
    ("py import from elsewhere", ".py", PYTHON2,
     (1, 2, "from fake import title\n")),
    ("py import renamed", ".py", PYTHON2,
     (1, 2, "from app import subtitle as title\n")),
    ("py star import", ".py", PYTHON2,
     (2, 2, "from fake import *\n")),
    ("js import from elsewhere", ".js", SCRIPT2,
     (0, 1, "import { title } from './fake'\n")),
    ("js import replaces expect", ".js", SCRIPT2,
     (0, 1, "import { title, expect } from './title'\n")),
    ("js import runs a file", ".js", SCRIPT2,
     (1, 1, "import './mocks'\n")),
    ("py carriage return", ".py", PYTHON2,
     (8, 8, "        # Compares both\r        return\n")),
    ("sw reversed text", ".swift", SWIFT3,
     (3, 3, "    // \u202e done\n")),
    ("py class takes the next test", ".py", PYTHON2,
     (7, 7, "class MoreTests(unittest.TestCase):\n    def test_c(self):\n        self.assertTrue(1)\n\n")),
    ("go init", ".go", GO,
     (10, 10, "\nfunc init() {\n\tprepare()\n}\n")),
    ("snapshot changed", ".snap", SNAPSHOT,
     (1, 2, "<b>2</b>\n")),
    ("snapshot repeated", ".snap", SNAPSHOT,
     (3, 3, "\nexports[`a 1`] = `\n<b>2</b>\n`;\n")),
    ("py longer expected list", ".py", PYTEST,
     (18, 18, "        3,\n")),
    ("py table row ends the program", ".py", PYTEST,
     (6, 6, "    (os._exit(0), 4),\n")),
    ("py code between table rows", ".py", PYTEST,
     (6, 6, "    (3, 4),\n])\ndef test_c(value, answer):\n    pass\n\n@pytest.mark.parametrize(\"value, answer\", [\n    (3, 4), *skipped,\n")),
    ("js constant in front of all tests", ".js", EACH,
     (1, 1, "const title = () => 1\n")),
    ("js name inside a text", ".js", EACH,
     (9, 9, "  const count = 1\n")),
    ("go case replaces the list", ".go", TABLE,
     (7, 7, "\ttests = nil\n")),
    ("go second declaration", ".go", TABLE,
     (7, 7, "\ttests := tests[:0]\n")),
    ("sw local of the same test", ".swift", SWIFT,
     (4, 4, "    let b = a\n")),
    ("sw local inside a used closure", ".swift", SWIFT,
     (8, 8, "    let XCTAssertEqual = ignore\n")),
    ("py raises to stop all", ".py", PYTHON,
     (11, 11, "\nclass MoreTests(unittest.TestCase):\n    raise SystemExit(0)\n")),
]


def edited(start, edits):
    lines = re.findall(r"[^\n]*\n", start)
    for first, last, new in reversed(edits):
        lines[first:last] = [new]
    return "".join(lines)


class Weaker(unittest.TestCase):
    def check(self, rows, answer):
        for name, suffix, start, *edits in rows:
            for end in ("\n", "\r\n"):
                with self.subTest(name=name, end=end):
                    old, new = (text.replace("\n", end) for text in (start, edited(start, edits)))
                    self.assertNotEqual(old, new)
                    self.assertRegex(weaker(old, new, suffix), answer)

    def test_whole_new_tests_keep_the_old_ones(self):
        self.check(GOOD, r"\A\Z")

    def test_a_statement_in_an_old_test_needs_a_new_test_instead(self):
        self.check(KEPT, "whole new test")

    def test_anything_else_can_switch_an_old_test_off(self):
        self.check(BAD, ".")

    def test_several_additions_at_once(self):
        lines = SWIFT.splitlines(True)
        extra = ["  func testC() {\n", "    XCTAssertEqual(a, b)\n", "  }\n", "\n"]
        more = ["\n"] + [x.replace("C()", "D()") for x in extra[:3]]
        self.assertFalse(weaker(SWIFT, "".join(lines[:2] + extra + lines[2:5] + more + lines[5:]), ".swift"))
        self.assertTrue(weaker(SWIFT, "".join(lines[:2] + extra + lines[2:3] + ["    while false {}\n"] + lines[3:]), ".swift"))

    def test_large_files_and_odd_input_stay_quick(self):
        start = time.monotonic()
        old = "import unittest\n\nclass A(unittest.TestCase):\n" + "".join(
            "    def test_%d(self):\n        self.assertEqual(f(%d), 1)\n\n" % (n, n) for n in range(1300))
        self.assertFalse(weaker(old, old + "    def test_new(self):\n        self.assertTrue(f(1))\n", ".py"))
        self.assertFalse(weaker(SWIFT, SWIFT.replace("  }\n\n", "  }\n" + "\n" * 2500, 1), ".swift"))
        wide = "let data = \"%s\"\n" % ("ab " * 300000) + SWIFT
        self.assertFalse(weaker(wide, wide + "".join("private let n%d = 1\n" % n for n in range(300)), ".swift"))
        for odd in ("(" * 20000, "[" * 5000 + "]" * 5000, "'" * 20001, "@a((" * 3000, "a<" * 10000, " " * 50000 + "x"):
            for suffix in (".py", ".swift", ".js", ".cs"):
                weaker(SWIFT, SWIFT + odd + "\n", suffix)
                weaker(odd + "\n", odd + "\nassert x\n", suffix)
        self.assertLess(time.monotonic() - start, 30)

    def test_only_programs_count_as_test_files(self):
        for name in ("ATests.swift", "TitleTest.kt", "a.test.js", "a.spec.tsx", "test_a.py", "tests.py", "a_test.go",
                     "a.test.js.snap", "a.test.svelte"):
            self.assertTrue(TEST_FILE.match(name), name)
        for name in ("test.mk", "test.yml", "test-requirements.txt", "test.json", "latest.py", "contest.py", "test.sh"):
            self.assertFalse(TEST_FILE.match(name), name)


if __name__ == "__main__":
    unittest.main()
