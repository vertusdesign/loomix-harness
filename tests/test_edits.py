"""Bypasses and ordinary additions that reviews of the rule for old test files found, and random edits of Python tests."""

from pathlib import Path
import io
import random
import sys
import types
import unittest
from unittest import mock

TOP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOP / "scripts"), str(TOP / "tests")]
from edits import weaker
from test_lite_tests import (EACH, GO, JAVA2, KOTLIN2, PYTEST, PYTHON2, RUBY, RUST, RUST2, SCRIPT2, SHARP, SNAPSHOT,
                             SWIFT, SWIFT3, SWIFT4, edited)


def ins(text, line, new):
    """Put new lines after the first line with this text, or before it with a leading "<"."""
    lines, key = text.splitlines(True), line.lstrip("<")
    at = next(n for n, other in enumerate(lines) if key in other) + (not line.startswith("<"))
    return "".join(lines[:at] + [new] + lines[at:])


P, J = PYTHON2, SCRIPT2
A = P.replace("unittest.TestCase", "unittest.IsolatedAsyncioTestCase")
G = """\
package app

import (
	"testing"
)

func TestA(t *testing.T) {
	got := Title()
	if got != 1 {
		t.Fatal(got)
	}
}
"""
ML = """\
import unittest
from app import (
    alpha,
    title,
)

class A(unittest.TestCase):
    def test_a(self):
        self.assertEqual(title(), 1)
"""
JM = """\
import {
  alpha,
  title,
} from './title'

describe('x', () => {
  test('a', () => {
    expect(title()).toBe(1)
  })
})
"""
JA = "import * as app from './app'\n" + J
RB = """\
require 'minitest/autorun'
class ATest < Minitest::Test
  def test_a
    assert_equal 1, title
  end
end
"""
PW = """\
import { test, expect } from '@playwright/test'

test('a', async ({ page }) => {
  await expect(page.locator('h1')).toHaveText('1')
})
"""
SN = "exports[`a 1`] = `\n<b>1</b>\n`;\n\nexports[`b 1`] = `\n<ul>\n  <li>1</li>\n</ul>\n`;\n"
INH = """\
import unittest
from app import size

class Base(unittest.TestCase):
    n = 1

    def test_size(self):
        self.assertEqual(size(self.n), self.n)

class Big(Base):
    n = 100

    def test_other(self):
        self.assertTrue(size(1))
"""
INH2 = """\
from shared import SharedTests

class Big(SharedTests):
    n = 100

    def test_other(self):
        self.assertTrue(size(1))
"""
KE = """\
import app.*

class ATest {
  @Test
  fun a() {
    assertEquals("1", make().label())
  }
}
"""
GE = "package app\n\nfunc ExampleTitle() {\n	fmt.Println(Title())\n	// Output: 1\n}\n"
PT = PYTEST
CART = """\
import unittest
from app import cart

class A(unittest.TestCase):
    def test_a(self):
        rows = cart()
        self.assertEqual(rows, [])
"""
LOOP = """\
import unittest
from app import title

class A(unittest.TestCase):
    def test_a(self):
        for value in (
            1,
            2
        ):
            self.assertEqual(title(value), value)
"""
PLAIN = ("import unittest\nimport app\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
         "        self.assertEqual(app.title(), 1)\n")
NODE = "import { title } from \"./app\";\nimport * as api from \"./api\";\n\ntest(\"a\", () => {\n  expect(title()).toBe(1);\n});\n"
MINI = "require \"minitest/autorun\"\n\nclass ATest < Minitest::Test\n  def test_a\n    assert_equal 1, App.title\n  end\nend\n"
XUNIT = "public class ATest\n{\n    [Fact]\n    public void A()\n    {\n        Assert.Equal(1, App.Title());\n    }\n}\n"
XC = "import XCTest\n\nfinal class ATests: XCTestCase {\n    func testA() {\n        XCTAssertEqual(title(), 1)\n    }\n}\n"
KT = "class ATest {\n  @Test\n  fun a() {\n    assertEquals(1, title())\n  }\n}\n"
JUNIT = "class ATest {\n  @Test\n  void a() {\n    assertEquals(1, App.title());\n  }\n}\n"

GOOD = [
    ("rb R1c nested in the new test class", ".rb",
     "require 'minitest/autorun'\n\nclass SizeTest < Minitest::Test\n  def test_size\n    assert_equal 1, total\n  end\nend\n",
     (7, 7, "\nclass LoaderTest < Minitest::Test\n  class Loader\n    def rows\n      [1]\n    end\n  end\n\n  def test_rows\n"
             "    assert_equal [1], Loader.new.rows\n  end\nend\n")),
    ("rb class nested in old class", ".rb", RB,
     (2, 2, "  class Loader\n    def rows\n      []\n    end\n  end\n\n")),
    ("js static in new class ok", ".js", SCRIPT2,
     (7, 7, "\nclass Fake {\n  static size = 1\n}\n")),
    ("go second stub with the same interface", ".go",
     "package app\n\nimport \"testing\"\n\ntype fakeStore struct{}\n\nfunc (f *fakeStore) Load() int { return 1 }\n\n"
     "func TestA(t *testing.T) {\n\tif Sync(&fakeStore{}) != 1 {\n\t\tt.Fatal()\n\t}\n}\n",
     (13, 13, "\ntype emptyStore struct{}\n\nfunc (e *emptyStore) Load() int { return 0 }\n\nfunc TestB(t *testing.T) {\n"
             "\tif Sync(&emptyStore{}) != 0 {\n\t\tt.Fatal()\n\t}\n}\n")),
    ("go error type", ".go",
     "package app\n\nimport \"testing\"\n\ntype fakeStore struct{}\n\nfunc (f *fakeStore) Load() int { return 1 }\n\n"
     "func TestA(t *testing.T) {\n\tif Sync(&fakeStore{}) != 1 {\n\t\tt.Fatal(err.Error())\n\t}\n}\n",
     (13, 13, "\ntype failure struct{}\n\nfunc (failure) Error() string { return \"x\" }\n")),
    ("swift second stub", ".swift",
     "import XCTest\nfinal class ATests: XCTestCase {\n  func testA() {\n    XCTAssertEqual(a, b)\n  }\n}\n\nstruct S1: Store {\n"
     "  func load() -> Int { 1 }\n}\n",
     (10, 10, "\nstruct S2: Store {\n  func load() -> Int { 2 }\n}\n")),
    ("rs second stub", ".rs", RUST,
     (3, 3, "\n    struct S;\n\n    impl Store for S {\n        fn shows(&self) -> i32 {\n            1\n        }\n    }\n")),
    ("ts test.fixme('b', fn)", ".ts", PW,
     (5, 5, "\ntest.fixme('b', async ({ page }) => {\n  await expect(page.locator('h1')).toHaveText('1')\n})\n")),
    ("java enum source", ".java",
     "@ExtendWith(MockitoExtension.class)\nclass CartTest {\n    @Mock\n    private Store store;\n\n    @InjectMocks\n"
     "    private Cart cart;\n\n    @Test\n    void adds() {\n        cart.add(1);\n        verify(store).save(1);\n    }\n}\n",
     (13, 13, "\n    @ParameterizedTest\n    @EnumSource(Kind.class)\n    void kinds(Kind kind) {\n"
             "        assertNotNull(cart.of(kind));\n    }\n")),
    ("kt runTest + coEvery", ".kt",
     "class CartTest {\n  private val store = mockk<Store>()\n  private lateinit var cart: Cart\n\n  @BeforeEach\n  fun setUp() {\n"
     "    cart = Cart(store)\n  }\n\n  @Test\n  fun adds() {\n    assertEquals(1, cart.size)\n  }\n}\n",
     (13, 13, "\n  @Test\n  fun loads() = runTest {\n    coEvery { store.load() } returns listOf(1)\n    cart.load()\n"
             "    assertEquals(1, cart.size)\n    coVerify(exactly = 1) { store.load() }\n  }\n")),
    ("kt lateinit var", ".kt",
     "class CartTest {\n  private val store = mockk<Store>()\n  private lateinit var cart: Cart\n\n  @BeforeEach\n  fun setUp() {\n"
     "    cart = Cart(store)\n  }\n\n  @Test\n  fun adds() {\n    assertEquals(1, cart.size)\n  }\n}\n",
     (3, 3, "  private lateinit var clock: Clock\n")),
    ("go suite helper", ".go",
     "package app\n\nimport (\n\t\"testing\"\n\n\t\"github.com/stretchr/testify/suite\"\n)\n\ntype CartSuite struct {\n"
     "\tsuite.Suite\n\tcart *Cart\n}\n\nfunc (s *CartSuite) TestAdds() {\n\ts.Equal(1, s.cart.Size())\n}\n\n"
     "func TestCartSuite(t *testing.T) {\n\tsuite.Run(t, new(CartSuite))\n}\n",
     (17, 17, "func (s *CartSuite) fill(n int) {\n\ts.cart.Add(n)\n}\n\n")),
    ("go httptest", ".go",
     "package app\n\nimport \"testing\"\n\ntype fakeStore struct{}\n\nfunc (f *fakeStore) Load() int { return 1 }\n\n"
     "func TestA(t *testing.T) {\n\tif Sync(&fakeStore{}) != 1 {\n\t\tt.Fatal()\n\t}\n}\n",
     (13, 13, "\nfunc TestB(t *testing.T) {\n"
             "\tsrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {\n"
             "\t\tw.WriteHeader(http.StatusOK)\n\t\t_, _ = w.Write([]byte(`{\"a\": 1}`))\n\t}))\n\tdefer srv.Close()\n"
             "\tif err := Load(srv.URL); err != nil {\n\t\tt.Fatalf(\"load: %v\", err)\n\t}\n}\n")),
    ("go const block", ".go",
     "package app\n\nimport \"testing\"\n\ntype fakeStore struct{}\n\nfunc (f *fakeStore) Load() int { return 1 }\n\n"
     "func TestA(t *testing.T) {\n\tif Sync(&fakeStore{}) != 1 {\n\t\tt.Fatal()\n\t}\n}\n",
     (13, 13, "\nconst (\n\tfirst  = 1\n\tsecond = 2\n)\n")),
    ("tsx waitFor", ".tsx",
     "import { render, screen } from '@testing-library/react'\nimport userEvent from '@testing-library/user-event'\n"
     "import { describe, expect, it, vi } from 'vitest'\nimport { Cart } from './Cart'\n\nvi.mock('./api')\n\n"
     "describe('Cart', () => {\n  beforeEach(() => {\n    vi.clearAllMocks()\n  })\n\n  it('shows the size', () => {\n"
     "    render(<Cart size={1} />)\n    expect(screen.getByText('1')).toBeInTheDocument()\n  })\n})\n",
     (16, 16, "\n  it('saves', async () => {\n    const onSave = vi.fn()\n    const user = userEvent.setup()\n"
             "    render(<Cart size={1} onSave={onSave} />)\n    await user.click(screen.getByRole('button', { name: /save/i }))\n"
             "    await waitFor(() => expect(onSave).toHaveBeenCalledWith({ id: 1 }))\n  })\n")),
    ("tsx new nested describe", ".tsx",
     "import { render, screen } from '@testing-library/react'\nimport userEvent from '@testing-library/user-event'\n"
     "import { describe, expect, it, vi } from 'vitest'\nimport { Cart } from './Cart'\n\nvi.mock('./api')\n\n"
     "describe('Cart', () => {\n  beforeEach(() => {\n    vi.clearAllMocks()\n  })\n\n  it('shows the size', () => {\n"
     "    render(<Cart size={1} />)\n    expect(screen.getByText('1')).toBeInTheDocument()\n  })\n})\n",
     (16, 16, "\n  describe('when empty', () => {\n    const items: Item[] = []\n\n    beforeEach(() => {\n"
             "      vi.mocked(load).mockResolvedValue(items)\n    })\n\n    it.each([\n      ['a', 1],\n      ['b', 2],\n"
             "    ])('shows %s', (name, size) => {\n      render(<Cart size={size} />)\n"
             "      expect(screen.getByText(name)).toBeVisible()\n    })\n  })\n")),
    ("ts path const", ".ts",
     "import { render, screen } from '@testing-library/react'\nimport userEvent from '@testing-library/user-event'\n"
     "import { describe, expect, it, vi } from 'vitest'\nimport { Cart } from './Cart'\n\nvi.mock('./api')\n\n"
     "describe('Cart', () => {\n  beforeEach(() => {\n    vi.clearAllMocks()\n  })\n\n  it('shows the size', () => {\n"
     "    render(<Cart size={1} />)\n    expect(screen.getByText('1')).toBeInTheDocument()\n  })\n})\n",
     (4, 4, "\nconst file = path.join(__dirname, 'a.json')\n")),
    ("ts JSON.stringify const", ".ts",
     "import { render, screen } from '@testing-library/react'\nimport userEvent from '@testing-library/user-event'\n"
     "import { describe, expect, it, vi } from 'vitest'\nimport { Cart } from './Cart'\n\nvi.mock('./api')\n\n"
     "describe('Cart', () => {\n  beforeEach(() => {\n    vi.clearAllMocks()\n  })\n\n  it('shows the size', () => {\n"
     "    render(<Cart size={1} />)\n    expect(screen.getByText('1')).toBeInTheDocument()\n  })\n})\n",
     (4, 4, "\nconst body = JSON.stringify({ a: 1 })\n")),
    ("rb shared_examples", ".rb",
     "require 'rails_helper'\n\nRSpec.describe Cart, type: :model do\n  let(:user) { create(:user) }\n"
     "  subject(:cart) { described_class.new(user) }\n\n  describe '#size' do\n    it 'counts' do\n"
     "      expect(cart.size).to eq(1)\n    end\n  end\nend\n",
     (11, 11, "\n  shared_examples 'a list' do\n    it 'is empty' do\n      expect(cart).to be_empty\n    end\n  end\n")),
    ("cs Moq test", ".cs",
     "using Moq;\nusing Xunit;\n\nnamespace App.Tests;\n\npublic class CartTests\n{\n"
     "    private readonly Mock<IStore> _store = new();\n\n    [Fact]\n    public void Adds()\n    {\n"
     "        var cart = new Cart(_store.Object);\n        Assert.Equal(1, cart.Size);\n    }\n}\n",
     (15, 15, "\n    [Fact]\n    public async Task Saves()\n    {\n"
             "        _store.Setup(x => x.SaveAsync(It.IsAny<int>())).ReturnsAsync(true);\n"
             "        var cart = new Cart(_store.Object);\n\n        await cart.SaveAsync(1);\n\n"
             "        _store.Verify(x => x.SaveAsync(1), Times.Once);\n    }\n")),
    ("cs MemberData", ".cs",
     "using Moq;\nusing Xunit;\n\nnamespace App.Tests;\n\npublic class CartTests\n{\n"
     "    private readonly Mock<IStore> _store = new();\n\n    [Fact]\n    public void Adds()\n    {\n"
     "        var cart = new Cart(_store.Object);\n        Assert.Equal(1, cart.Size);\n    }\n}\n",
     (15, 15, "\n    public static IEnumerable<object[]> Rows => new[] { new object[] { 1, 2 } };\n\n    [Theory]\n"
             "    [MemberData(nameof(Rows))]\n    public void Sums(int a, int b)\n    {\n        Assert.True(a < b);\n    }\n")),
    ("rs helper + tokio", ".rs",
     "#[cfg(test)]\nmod tests {\n    use super::*;\n\n    fn cart() -> Cart {\n        Cart::new()\n    }\n\n    #[test]\n"
     "    fn adds() {\n        assert_eq!(cart().size(), 1);\n    }\n}\n",
     (12, 12, "\n    #[tokio::test]\n    async fn saves() -> anyhow::Result<()> {\n        let mut c = cart();\n"
             "        c.save().await?;\n        assert!(matches!(c.state(), State::Saved { .. }));\n        Ok(())\n    }\n")),
    ("py hypothesis", ".py",
     "import pytest\n\nfrom app import Cart\n\n\n@pytest.fixture\ndef cart(tmp_path):\n    return Cart(tmp_path)\n\n\n"
     "class TestCart:\n    def test_adds(self, cart):\n        assert cart.size == 1\n",
     (13, 13, "\n\n@given(st.lists(st.integers(min_value=1), max_size=3))\ndef test_any(rows):\n"
             "    assert Cart(rows).size == len(rows)\n")),
    ("py const own class", ".py",
     "import pytest\n\nfrom app import Cart\n\n\n@pytest.fixture\ndef cart(tmp_path):\n    return Cart(tmp_path)\n\n\n"
     "class TestCart:\n    def test_adds(self, cart):\n        assert cart.size == 1\n",
     (13, 13, "\n\nclass Row:\n    def __init__(self, a):\n        self.a = a\n\n\nROWS = [Row(1), Row(2)]\n")),
    ("py parametrize new dataclass w/ method", ".py",
     "import pytest\n\nfrom app import Cart\n\n\n@pytest.fixture\ndef cart(tmp_path):\n    return Cart(tmp_path)\n\n\n"
     "class TestCart:\n    def test_adds(self, cart):\n        assert cart.size == 1\n",
     (13, 13, "\n\n@dataclass\nclass Row:\n    a: int\n\n    def double(self):\n        return self.a * 2\n\n\n"
             "@pytest.mark.parametrize(\"row\", [Row(1), Row(2)])\ndef test_row(row):\n    assert row.double()\n")),
    ("swift async test", ".swift",
     "import XCTest\n@testable import App\n\n@MainActor\nfinal class CartTests: XCTestCase {\n  private var cart: Cart!\n\n"
     "  override func setUp() async throws {\n    cart = Cart()\n  }\n\n  func testAdds() {\n    XCTAssertEqual(cart.size, 1)\n"
     "  }\n}\n",
     (14, 14, "\n  func testLoads() async throws {\n    let store = StoreStub(rows: [1, 2])\n    cart = Cart(store: store)\n\n"
             "    try await cart.load()\n\n    XCTAssertEqual(cart.rows.map(\\.id), [1, 2])\n"
             "    await XCTAssertThrowsErrorAsync(try await cart.fail())\n  }\n"),
     (15, 15, "\nprivate struct StoreStub: Store {\n  let rows: [Int]\n\n  func load() async throws -> [Int] { rows }\n}\n")),
    ("py way out: subclass of the fake", ".py",
     "import unittest\nfrom app import Store, sync\n\nclass FakeStore(Store):\n    def load(self):\n        return [1]\n\n"
     "class A(unittest.TestCase):\n    def test_sync(self):\n        self.assertEqual(sync(FakeStore()), \"saved\")\n",
     (10, 10, "\nclass SavingStore(FakeStore):\n    def save(self, rows):\n        return True\n\nclass B(unittest.TestCase):\n"
             "    def test_save(self):\n        self.assertTrue(SavingStore().save([1]))\n")),
    ("cs const int", ".cs", SHARP,
     (2, 2, "    private const int Size = 3;\n\n")),
    ("kt const val in old companion", ".kt",
     "class ATest {\n  @Test\n  fun a() {\n    assertEquals(1, title())\n  }\n\n  companion object {\n"
     "    private const val SIZE = 1\n  }\n}\n",
     (8, 8, "    private const val MORE = 2\n")),
    ("kt const val top", ".kt", KOTLIN2,
     (6, 6, "\nprivate const val SIZE = 2\n")),
    ("swift implicitly unwrapped var", ".swift", SWIFT3,
     (2, 2, "  private var store: FakeStore!\n")),
    ("swift optional var", ".swift", SWIFT3,
     (2, 2, "  private var store: FakeStore?\n")),
    ("swift typealias top", ".swift", SWIFT3,
     (6, 6, "\nprivate typealias Row = (Int, Int)\n")),
    ("kt typealias", ".kt", KOTLIN2,
     (6, 6, "\ntypealias Row = Pair<Int, Int>\n")),
    ("go type func", ".go", GO,
     (10, 10, "\ntype loader func() int\n")),
    ("go type block var", ".go", GO,
     (10, 10, "\nvar (\n\tfirst  = 1\n\tsecond = 2\n)\n")),
    ("rs type", ".rs", RUST,
     (3, 3, "\n    type Row = (i32, i32);\n")),
    ("rs static", ".rs", RUST,
     (3, 3, "\n    static SIZE: usize = 2;\n")),
    ("java setPrice helper", ".java", JAVA2,
     (5, 5, "\n    @Test\n    void b() {\n        setPrice(1);\n    }\n\n    private void setPrice(int price) {\n"
             "        cart.price(price);\n    }\n")),
    ("java runTwice helper", ".java", JAVA2,
     (5, 5, "\n    @Test\n    void b() {\n        runTwice(1);\n    }\n\n    private void runTwice(int price) {\n"
             "        cart.price(price);\n    }\n")),
    ("rb helper to_row", ".rb", RB,
     (5, 5, "\n  def to_row(x)\n    [x]\n  end\n\n  def test_b\n    assert_equal [1], to_row(1)\n  end\n")),
    ("js wrapped class and arrow", ".js", NODE,
     (6, 6, "\nclass Fake\n  extends Object {\n  size = 1;\n}\n\nconst load = () =>\n  api\n    .load(1)\n    .then((row) => row);\n")),
    ("ts wrapped types", ".ts", NODE,
     (6, 6, "\ntype Size =\n  | \"a\"\n  | \"b\";\ntype Load = (size: Size) => {\n  rows: number;\n};\n")),
    ("kt wrapped function", ".kt", KT,
     (5, 5, "\n  private fun rows(): List<Int> =\n    listOf(1, 2)\n\n  private data class Row(\n    val size: Int,\n  )\n")),
    ("sw wrapped generic", ".swift", XC,
     (7, 7, "\nprivate func first<T>(_ rows: [T]) -> T?\n    where T: Equatable {\n    rows.first\n}\n")),
    ("go row", ".go",
     "package app\n\nimport \"testing\"\n\nfunc TestA(t *testing.T) {\n\ttests := []struct {\n\t\tname string\n\t\twant int\n\t}{\n"
     "\t\t{\"a\", 1},\n\t}\n\tfor _, tc := range tests {\n\t\tt.Run(tc.name, func(t *testing.T) {\n"
     "\t\t\tif got := Title(tc.name); got != tc.want {\n\t\t\t\tt.Fatal(got)\n\t\t\t}\n\t\t})\n\t}\n}\n",
     (10, 10, "\t\t{\"b\", 2},\n")),
    ("go row multi-line", ".go",
     "package app\n\nimport \"testing\"\n\nfunc TestA(t *testing.T) {\n\ttests := []struct {\n\t\tname string\n\t\twant int\n\t}{\n"
     "\t\t{\"a\", 1},\n\t}\n\tfor _, tc := range tests {\n\t\tt.Run(tc.name, func(t *testing.T) {\n"
     "\t\t\tif got := Title(tc.name); got != tc.want {\n\t\t\t\tt.Fatal(got)\n\t\t\t}\n\t\t})\n\t}\n}\n",
     (10, 10, "\t\t{\n\t\t\tname: \"b\",\n\t\t\twant: 2,\n\t\t},\n")),
    ("js multi-line object row", ".js",
     "import { title } from './title'\n\ntest.each([\n  {\n    a: 1,\n    b: 2,\n  },\n])('a %s', ({ a, b }) => {\n"
     "  expect(title(a)).toBe(b)\n})\n",
     (7, 7, "  {\n    a: 2,\n    b: 3,\n  },\n")),
    ("js multi-line row before", ".js",
     "import { title } from './title'\n\ntest.each([\n  {\n    a: 1,\n    b: 2,\n  },\n])('a %s', ({ a, b }) => {\n"
     "  expect(title(a)).toBe(b)\n})\n",
     (3, 3, "  {\n    a: 2,\n    b: 3,\n  },\n")),
    ("ts type union", ".ts", SCRIPT2,
     (1, 1, "\ntype Kind = 'a' | 'b'\n")),
    ("ts enum", ".ts", SCRIPT2,
     (1, 1, "\nenum Kind {\n  A = 'a',\n}\n")),
    ("ts const obj w/ arrow", ".ts", SCRIPT2,
     (1, 1, "\nconst api = {\n  load: async () => [1],\n}\n")),
    ("ts const mock vi.fn", ".ts", SCRIPT2,
     (1, 1, "\nconst onSave = vi.fn()\n")),
    ("ts const template", ".ts", SCRIPT2,
     (1, 1, "\nconst url = `${base2}/a`\n")),
    ("ts describe w/ test.use", ".ts", PW,
     (5, 5, "\ntest.describe('mobile', () => {\n  test.use({ viewport: { width: 1, height: 2 } })\n\n"
             "  test('b', async ({ page }) => {\n    await expect(page.locator('h1')).toHaveText('1')\n  })\n})\n")),
    ("swift protocol", ".swift", SWIFT3,
     (6, 6, "\nprivate protocol Loading {\n  func load()\n}\n")),
    ("swift private enum", ".swift", SWIFT3,
     (6, 6, "\nprivate enum Failure: Error {\n  case offline\n}\n")),
    ("java private field new", ".java", JAVA2,
     (1, 1, "    private final FakeApi api = new FakeApi();\n\n")),
    ("java List.of const", ".java", JAVA2,
     (1, 1, "    private static final List<Integer> ROWS = List.of(1, 2);\n\n")),
    ("java text block", ".java", JAVA2,
     (5, 5, "\n    @Test\n    void b() {\n        String json = \"\"\"\n            {\"a\": 1}\n            \"\"\";\n"
             "        assertEquals(1, parse(json));\n    }\n")),
    ("rs const", ".rs", RUST,
     (3, 3, "\n    const SIZE: usize = 2;\n")),
    ("rs derive struct", ".rs", RUST,
     (3, 3, "\n    #[derive(Debug, Clone)]\n    struct Row {\n        a: i32,\n    }\n")),
    ("py mock const", ".py", PYTHON2,
     (2, 2, "\nAPI = MagicMock()\n")),
    ("py helper decorated new-line contextmanager", ".py", PYTHON2,
     (2, 2, "\n@contextmanager\ndef fake():\n    yield 1\n")),
    ("py enum class", ".py", PYTHON2,
     (2, 2, "\nclass Kind(Enum):\n    A = auto()\n")),
    ("py const uuid.UUID", ".py", PYTHON2,
     (2, 2, "\nKEY = uuid.UUID(int=1)\n")),
    ("py const os.path.join(dirname)", ".py", PYTHON2,
     (2, 2, "\nHERE = os.path.dirname(os.path.abspath(__file__))\nDATA = os.path.join(HERE, 'data')\n")),
    ("ts test.skip string new", ".ts", PW,
     (5, 5, "\ntest.skip('b', async () => {})\n")),
    ("rb it_behaves in new context", ".rb", RUBY,
     (4, 4, "\n  context 'admin' do\n    let(:admin) { build(:admin) }\n\n    it 'b' do\n      expect(admin).to be_valid\n"
             "    end\n  end\n")),
    ("py class body for in new class nested enum", ".py", PYTHON2,
     (10, 10, "\nclass B(unittest.TestCase):\n    class Kind(Enum):\n        A = 1\n\n    def test_x(self):\n"
             "        self.assertTrue(1)\n")),
    ("cs new Fact between two", ".cs",
     "using Xunit;\n\nnamespace App.Tests;\n\npublic class ATests\n{\n    [Fact]\n    public void Shows()\n    {\n"
     "        Assert.Equal(1, Title());\n    }\n\n    [Fact]\n    public void Hides()\n    {\n        Assert.Equal(2, Title());\n"
     "    }\n}\n",
     (6, 6, "    [Fact]\n    public void More()\n    {\n        Assert.Equal(1, Size());\n    }\n\n")),
    ("cs new Fact in the middle", ".cs",
     "using Xunit;\n\nnamespace App.Tests;\n\npublic class ATests\n{\n    [Fact]\n    public void Shows()\n    {\n"
     "        Assert.Equal(1, Title());\n    }\n\n    [Fact]\n    public void Hides()\n    {\n        Assert.Equal(2, Title());\n"
     "    }\n}\n",
     (13, 13, "    public void More()\n    {\n        Assert.Equal(1, Size());\n    }\n\n    [Fact]\n")),
    ("cs field first", ".cs",
     "using Xunit;\n\nnamespace App.Tests;\n\npublic class ATests\n{\n    [Fact]\n    public void Shows()\n    {\n"
     "        Assert.Equal(1, Title());\n    }\n\n    [Fact]\n    public void Hides()\n    {\n        Assert.Equal(2, Title());\n"
     "    }\n}\n",
     (6, 6, "    private readonly FakeApi api = new FakeApi();\n\n")),
    ("cs helper before Fact", ".cs",
     "using Xunit;\n\nnamespace App.Tests;\n\npublic class ATests\n{\n    [Fact]\n    public void Shows()\n    {\n"
     "        Assert.Equal(1, Title());\n    }\n\n    [Fact]\n    public void Hides()\n    {\n        Assert.Equal(2, Title());\n"
     "    }\n}\n",
     (6, 6, "    private static FakeApi MakeApi()\n    {\n        return new FakeApi();\n    }\n\n")),
    ("cs InlineData w/ array", ".cs",
     "using Xunit;\n\nnamespace App.Tests;\n\npublic class ATests\n{\n    [Theory]\n    [InlineData(1)]\n    public void Shows()\n"
     "    {\n        Assert.Equal(1, Title());\n    }\n\n    [Fact]\n    public void Hides()\n    {\n"
     "        Assert.Equal(2, Title());\n    }\n}\n",
     (8, 8, "    [InlineData(new[] { 1, 2 }, typeof(int))]\n")),
    ("js require grown", ".js",
     "const { title } = require('./title')\n\ndescribe('x', () => {\n  test('a', () => {\n    expect(title()).toBe(1)\n  })\n})\n",
     (0, 1, "const { title, subtitle } = require('./title')\n"),
     (7, 7, "\ntest('b', () => {\n  expect(subtitle()).toBe(1)\n})\n")),
    ("tsx default+named grown", ".tsx",
     "import React, { useState } from 'react'\nimport { title } from './title'\n\ndescribe('x', () => {\n  test('a', () => {\n"
     "    expect(title()).toBe(1)\n  })\n})\n",
     (0, 1, "import React, { useState, useEffect } from 'react'\n")),
    ("ts grown import over the width (prettier)", ".ts", SCRIPT2,
     (0, 1, "import {\n  title,\n  subtitle,\n} from './title'\n")),
    ("js each row no trailing comma, prettier adds", ".js",
     "const size = 1\n\ntest.each([\n  [1, 2]\n])('a %s', (a, b) => {\n  expect(title(a)).toBe(b)\n})\n\ntest('b', () => {\n"
     "  expect(`${count} rows`).toBe(size)\n})\n",
     (3, 4, "  [1, 2],\n  [2, 3]\n")),
    ("java csv row first", ".java",
     "class ATest {\n    @ParameterizedTest\n    @CsvSource({\n        \"a, 1\",\n        \"b, 2\"\n    })\n"
     "    void a(String a, int b) {\n        assertEquals(b, title(a));\n    }\n}\n",
     (3, 3, "        \"c, 3\",\n")),
    ("rs use grown", ".rs",
     "use crate::{title};\n\n#[test]\nfn a() {\n    assert_eq!(title(), 1);\n}\n",
     (0, 1, "use crate::{size, title};\n")),
    ("rb nested describe Const", ".rb",
     "require 'rails_helper'\n\nRSpec.describe User do\n  let(:user) { build(:user) }\n\n  it 'a' do\n"
     "    expect(user.title).to eq(1)\n  end\nend\n",
     (8, 8, "\n  describe Admin do\n    it 'b' do\n      expect(1).to eq(1)\n    end\n  end\n")),
    ("rb it without name", ".rb",
     "require 'rails_helper'\n\nRSpec.describe User do\n  let(:user) { build(:user) }\n\n  it 'a' do\n"
     "    expect(user.title).to eq(1)\n  end\nend\n",
     (8, 8, "\n  it do\n    expect(user).to be_valid\n  end\n")),
    ("rb it one-line", ".rb",
     "require 'rails_helper'\n\nRSpec.describe User do\n  let(:user) { build(:user) }\n\n  it 'a' do\n"
     "    expect(user.title).to eq(1)\n  end\nend\n",
     (8, 8, "\n  it { is_expected.to be_valid }\n")),
    ("rb let in old describe + test", ".rb",
     "require 'rails_helper'\n\nRSpec.describe User do\n  let(:user) { build(:user) }\n\n  it 'a' do\n"
     "    expect(user.title).to eq(1)\n  end\nend\n",
     (8, 8, "\n  let(:admin) { build(:admin) }\n\n  it 'b' do\n    expect(admin).to be_valid\n  end\n")),
    ("py same test name in new TestX class", ".py", PYTEST,
     (20, 20, "\n\nclass TestTitle:\n    def test_a(self):\n        assert title(1)\n")),
    ("go second import line", ".go", GO,
     (3, 3, "import \"strings\"\n")),
    ("swift helper before @Test", ".swift", SWIFT4,
     (3, 3, "  private func make() -> Int { 1 }\n\n")),
    ("swift extension with conformance", ".swift", SWIFT3,
     (6, 6, "\nextension User: Equatable {}\n")),
    ("py sorted key lambda", ".py", PLAIN,
     (6, 6, "\nX = sorted([[2], [1]], key=lambda x: x[0])\n\nclass N(unittest.TestCase):\n    def test_n(self):\n"
             "        self.assertTrue(X)\n")),
    ("py ids lambda", ".py", PLAIN,
     (6, 6, "\n@pytest.mark.parametrize('a', [1], ids=lambda x: str(x))\ndef test_n(a):\n    assert a\n")),
    ("py ids str", ".py", PLAIN,
     (6, 6, "\n@pytest.mark.parametrize('a', [1], ids=str)\ndef test_n(a):\n    assert a\n")),
    ("py params functions", ".py", PLAIN,
     (6, 6, "\ndef one():\n    return 1\n\n@pytest.mark.parametrize('make', [one])\ndef test_n(make):\n    assert make()\n")),
    ("py plain dataclass const", ".py", PLAIN,
     (6, 6, "\n@dataclass\nclass Row:\n    a: int = 1\n    b: list = field(default_factory=list)\n\nX = Row()\n\n"
             "class N(unittest.TestCase):\n    def test_n(self):\n        self.assertTrue(X)\n")),
    ("js class with ctor in test", ".js", NODE,
     (6, 6, "\nclass Fake {\n  constructor(size) {\n    this.size = size;\n  }\n}\n\ntest(\"b\", () => {\n"
             "  expect(new Fake(1).size).toBe(1);\n});\n")),
    ("js gql", ".js",
     "import { gql } from \"x\";\nimport { title } from \"./app\";\nimport * as api from \"./api\";\n\ntest(\"a\", () => {\n"
     "  expect(title()).toBe(1);\n});\n",
     (7, 7, "\nconst QUERY = gql`\n  { a }\n`;\n\ntest(\"b\", () => {\n  expect(QUERY).toBe(1);\n});\n")),
    ("js each table", ".js", NODE,
     (6, 6, "\ntest.each`\n  a | b\n  ${1} | ${2}\n`(\"b $a\", ({ a, b }) => {\n  expect(a).toBe(b);\n});\n")),
    ("js template title", ".js", NODE,
     (6, 6, "\nconst name = \"x\";\n\ntest(`b ${name}`, () => {\n  expect(`${title()}`).toBe(\"1\");\n});\n")),
    ("js multi line title", ".js", NODE,
     (6, 6, "\ntest(\n  \"b\",\n  async () => {\n    expect(`${title()}`).toBe(\"1\");\n  },\n  1000,\n);\n")),
    ("swift struct field", ".swift", XC,
     (6, 6, "\n    private let row = Row(size: 1)\n\n    func testB() {\n        XCTAssertEqual(row.size, 1)\n    }\n"),
     (7, 7, "\nprivate struct Row {\n    let size: Int\n}\n")),
    ("kt data class", ".kt", KOTLIN2,
     (5, 5, "\n  private val row = Row(1)\n"),
     (6, 6, "\nprivate data class Row(val size: Int)\n")),
    ("java record", ".java", JUNIT,
     (5, 5, "\n  private final Row row = new Row(1);\n"),
     (6, 6, "\nrecord Row(int size) {}\n")),
    ("java class with ctor in test", ".java", JUNIT,
     (5, 5, "\n  @Test\n  void b() {\n    assertEquals(1, new Row(1).size);\n  }\n"),
     (6, 6, "\nclass Row {\n  final int size;\n\n  Row(int size) {\n    this.size = size;\n  }\n}\n")),
    ("rb interp in test", ".rb", MINI,
     (7, 7, "\ndescribe \"b\" do\n  it \"a\" do\n    assert_equal \"1\", \"#{App.title}\"\n  end\nend\n")),
    ("js require of a file", ".js", J, ins(J,"import","const mocks = require('./mocks')\n")),
    ("py factory boy class", ".py", PYTEST,
     (2, 2, "\nclass UserFactory(factory.Factory):\n    class Meta:\n        model = User\n\n    name = \"a\"\n")),
    ("py dataclass helper", ".py", PYTEST,
     (2, 2, "\n@dataclass\nclass Row:\n    name: str\n    size: int = 1\n")),
    ("py fake with methods", ".py", PYTEST,
     (2, 2, "\nclass FakeClock:\n    def __init__(self):\n        self.now = 0\n\n    def tick(self):\n        self.now += 1\n")),
    ("py path const", ".py", PYTEST,
     (2, 2, "\nFIXTURES = Path(__file__).parent / \"fixtures\"\n")),
    ("py re const", ".py", PYTEST,
     (2, 2, "\nID = re.compile(r\"\\d+\")\n")),
    ("py dedent const", ".py", PYTEST,
     (2, 2, "\nTEXT = textwrap.dedent(\"\"\"\\\n    a\n    b\n\"\"\")\n")),
    ("py logger", ".py", PYTEST,
     (2, 2, "\nlogger = logging.getLogger(__name__)\n")),
    ("py skip mark const", ".py", PYTEST,
     (2, 2, "\nneeds_net = pytest.mark.skipif(not os.environ.get(\"NET\"), reason=\"network\")\n")),
    ("py fixture yield tmp", ".py", PYTEST,
     (20, 20, "\n\n@pytest.fixture\ndef db(tmp_path):\n    conn = connect(tmp_path / \"a.db\")\n    yield conn\n    conn.close()\n\n"
             "\ndef test_db(db):\n    assert db.execute(\"select 1\")\n")),
    ("py monkeypatch.setattr obj", ".py",
     "import app\nimport pytest\nfrom app import title\n\n@pytest.mark.parametrize(\"value, answer\", [\n    (1, 2),\n    (2, 3),\n"
     "])\ndef test_a(value, answer):\n    assert title(value) == answer\n\ndef test_b():\n    for value in (\n        1,\n"
     "        2,\n    ):\n        assert title(value)\n    assert title.all() == [\n        1,\n        2,\n    ]\n",
     (21, 21, "\n\ndef test_env(monkeypatch):\n    monkeypatch.setattr(app, \"title\", lambda x: 1)\n    assert title(1)\n")),
    ("py caplog/raises match", ".py", PYTEST,
     (20, 20, "\n\ndef test_bad():\n    with pytest.raises(ValueError, match=\"bad\"):\n        title(None)\n")),
    ("py async pytest", ".py", PYTEST,
     (20, 20, "\n\n@pytest.mark.asyncio\nasync def test_async():\n    assert await load() == 1\n")),
    ("py parametrize with ids", ".py", PYTEST,
     (20, 20, "\n\n@pytest.mark.parametrize(\"a\", [1, 2], ids=str)\ndef test_ids(a):\n    assert title(a)\n")),
    ("py new class setUpClass", ".py", PYTHON2,
     (10, 10, "\n\nclass More(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n        cls.x = 1\n\n"
             "    def test_x(self):\n        self.assertTrue(self.x)\n")),
    ("py skipUnless new test", ".py", PYTHON2,
     (10, 10, "\n    @unittest.skipUnless(sys.platform == \"darwin\", \"mac\")\n    def test_c(self):\n"
             "        self.assertTrue(title())\n")),
    ("py mock patch ctx", ".py", PYTHON2,
     (10, 10, "\n    def test_c(self):\n        with mock.patch(\"app.title\", return_value=3):\n"
             "            self.assertEqual(title(), 3)\n")),
    ("py new test sets attr of response", ".py", PYTHON2,
     (10, 10, "\n    def test_c(self):\n        user = User()\n        user.name = \"a\"\n"
             "        self.assertEqual(user.name, \"a\")\n")),
    ("py sys.exit in script text/ sys.argv", ".py", PYTHON2,
     (10, 10, "\n    def test_c(self):\n"
             "        with mock.patch.object(sys, \"argv\", [\"a\"]), self.assertRaises(SystemExit) as e:\n            main()\n"
             "        self.assertEqual(e.exception.code, 2)\n")),
    ("py proc.kill", ".py", PYTHON2,
     (10, 10, "\n    def test_c(self):\n        proc = subprocess.Popen([\"a\"])\n        os.kill(proc.pid, signal.SIGTERM)\n"
             "        self.assertEqual(proc.wait(), 3)\n")),
    ("py subtest row", ".py",
     "import unittest\nfrom app import title\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n\n    def test_b(self):\n        for value, want in [(1, 2)]:\n"
     "            with self.subTest(value=value):\n                self.assertEqual(title(value), want)\n",
     (8, 9, "        for value, want in [(1, 2), (2, 3)]:\n")),
    ("py CASES row lambda", ".py",
     "CASES = [\n    (1, 2),\n]\n\n\n@pytest.mark.parametrize(\"a, b\", CASES)\ndef test_a(a, b):\n    assert title(a) == b\n",
     (2, 2, "    (lambda: 1, 2),\n")),
    ("py import unittest.mock", ".py", PYTHON2,
     (1, 1, "import unittest.mock\n")),
    ("py fixture autouse in new class", ".py", PYTEST,
     (20, 20, "\n\nclass TestMore:\n    @pytest.fixture(autouse=True)\n    def rows(self):\n        self.rows = [1]\n\n"
             "    def test_x(self):\n        assert self.rows\n")),
    ("py fixture name= in new", ".py", PYTEST,
     (20, 20, "\n\n@pytest.fixture(name=\"rows\")\ndef rows_fixture():\n    return [1]\n\n\ndef test_x(rows):\n    assert rows\n")),
    ("ts factory arrow object", ".ts", SCRIPT2,
     (1, 1, "\nconst makeUser = (overrides = {}) => ({ id: 1, name: 'a', ...overrides })\n")),
    ("ts factory arrow object ml", ".ts", SCRIPT2,
     (1, 1, "\nconst makeUser = (overrides: Partial<User> = {}): User => ({\n  id: 1,\n  ...overrides,\n})\n")),
    ("ts sleep arrow", ".ts", SCRIPT2,
     (1, 1, "\nconst sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))\n")),
    ("tsx wrapper jsx", ".tsx", SCRIPT2,
     (1, 1, "\nconst wrapper = ({ children }) => <Provider>{children}</Provider>\n")),
    ("ts function factory", ".ts", SCRIPT2,
     (1, 1, "\nfunction makeUser(overrides: Partial<User> = {}): User {\n  return { id: 1, ...overrides }\n}\n")),
    ("ts type alias", ".ts", SCRIPT2,
     (1, 1, "\ntype Row = { id: number }\n")),
    ("ts interface", ".ts", SCRIPT2,
     (1, 1, "\ninterface Row {\n  id: number\n}\n")),
    ("tsx userEvent.setup in test", ".tsx", SCRIPT2,
     (6, 6, "\n  it('b', async () => {\n    const user = userEvent.setup()\n    render(<Title size={1} />)\n"
             "    await user.click(screen.getByRole('button', { name: /save/i }))\n"
             "    expect(screen.getByText('a')).toBeInTheDocument()\n  })\n")),
    ("tsx jsx url", ".tsx", SCRIPT2,
     (6, 6, "\n  it('b', () => {\n    render(<a href=\"https://a.b/c\">x</a>)\n    expect(screen.getByText('a')).toBeVisible()\n"
             "  })\n")),
    ("ts abort controller", ".ts", SCRIPT2,
     (6, 6, "\n  it('b', async () => {\n    const controller = new AbortController()\n    controller.abort()\n"
             "    await expect(load(controller.signal)).rejects.toThrow()\n  })\n")),
    ("ts pw route glob", ".ts", PW,
     (5, 5, "\ntest('b', async ({ page }) => {\n  await page.route('**/api/items', (route) => route.fulfill({ json: [] }))\n"
             "  await expect(page.locator('li')).toHaveCount(0)\n})\n")),
    ("ts jsdoc helper", ".ts", SCRIPT2,
     (1, 1, "\n/**\n * Makes a user.\n * @param {string} name\n */\nfunction makeUser(name) {\n  return { name }\n}\n")),
    ("ts expected prop", ".ts", SCRIPT2,
     (6, 6, "\n  it('b', () => {\n    const row = {}\n    row.expected = 2\n    expect(row.expected).toBe(2)\n  })\n")),
    ("ts vi.spyOn restore", ".ts", SCRIPT2,
     (6, 6, "\n  it('b', () => {\n    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})\n    title()\n"
             "    expect(spy).toHaveBeenCalledTimes(1)\n    spy.mockRestore()\n  })\n")),
    ("ts it.todo", ".ts", SCRIPT2,
     (6, 6, "\n  it.todo('shows more')\n")),
    ("ts test.skip new", ".ts", SCRIPT2,
     (6, 6, "\n  it.skip('b', () => {\n    expect(title()).toBe(1)\n  })\n")),
    ("ts each object table", ".ts", SCRIPT2,
     (6, 6, "\n  it.each([\n    { a: 1, b: 2 },\n    { a: 2, b: 3 },\n  ])('adds $a', ({ a, b }) => {\n"
             "    expect(title(a)).toBe(b)\n  })\n")),
    ("js each row object", ".js",
     "const size = 1\n\ntest.each([\n  { a: 1, b: 2 },\n])('a %s', (a, b) => {\n  expect(title(a)).toBe(b)\n})\n\n"
     "test('b', () => {\n  expect(`${count} rows`).toBe(size)\n})\n",
     (4, 4, "  { a: 2, b: 3 },\n")),
    ("js each row undefined/neg", ".js", EACH,
     (4, 4, "  [-1, undefined],\n")),
    ("js each row date", ".js", EACH,
     (4, 4, "  [new Date('2020-01-01'), 3],\n")),
    ("tsx import default+named", ".tsx", SCRIPT2,
     (1, 1, "import React, { useState } from 'react'\n")),
    ("ts import grown + alias", ".ts", SCRIPT2,
     (0, 1, "import { title, load as read } from './title'\n")),
    ("ts import extends type", ".ts", SCRIPT2,
     (0, 1, "import { title, type Row } from './title'\n")),
    ("ts test w/ options", ".ts", SCRIPT2,
     (6, 6, "\n  it('b', { timeout: 1000 }, async () => {\n    expect(title()).toBe(1)\n  })\n")),
    ("mjs node:test", ".mjs",
     "import test from 'node:test'\nimport assert from 'node:assert/strict'\n\ntest('a', () => {\n  assert.equal(title(), 1)\n})\n",
     (6, 6, "\ntest('b', async (t) => {\n  await t.test('c', () => {\n    assert.deepEqual(title(), [1])\n  })\n})\n")),
    ("ts describe w/ let+beforeEach", ".ts", SCRIPT2,
     (7, 7, "\ndescribe('more', () => {\n  let server: Server\n\n  beforeEach(async () => {\n    server = await start()\n  })\n\n"
             "  afterEach(() => server.close())\n\n  it('b', () => {\n    expect(server.url).toBe(1)\n  })\n})\n")),
    ("ts describe.each", ".ts", SCRIPT2,
     (7, 7, "\ndescribe.each([1, 2])('more %s', (size) => {\n  it('b', () => {\n    expect(load(size)).toBe(1)\n  })\n})\n")),
    ("swift setUp in new class w/ continueAfterFailure", ".swift", SWIFT3,
     (6, 6, "\nfinal class UITests: XCTestCase {\n  override func setUpWithError() throws {\n    continueAfterFailure = false\n"
             "  }\n\n  func testB() {\n    XCTAssertTrue(true)\n  }\n}\n")),
    ("swift mock class expected", ".swift", SWIFT3,
     (5, 5, "\n  func testB() {\n    let mock = ServiceMock()\n    mock.expectedResult = .success(1)\n"
             "    XCTAssertEqual(mock.calls, 1)\n  }\n")),
    ("swift mock class", ".swift", SWIFT3,
     (6, 6, "\nprivate final class ServiceMock: Service {\n  var calls = 0\n\n  func load() async throws -> Int {\n"
             "    calls += 1\n    return 1\n  }\n}\n")),
    ("swift expectation", ".swift", SWIFT3,
     (5, 5, "\n  func testB() {\n    let done = expectation(description: \"done\")\n    load { result in\n"
             "      XCTAssertEqual(result, 1)\n      done.fulfill()\n    }\n    wait(for: [done], timeout: 1)\n  }\n")),
    ("swift computed property", ".swift", SWIFT3,
     (2, 2, "  private var sut: Title { Title() }\n\n")),
    ("swift make sut func", ".swift", SWIFT3,
     (2, 2, "  private func makeSUT(file: StaticString = #filePath, line: UInt = #line) -> Title {\n    let sut = Title()\n"
             "    addTeardownBlock { [weak sut] in\n      XCTAssertNil(sut, file: file, line: line)\n    }\n    return sut\n  }\n\n")),
    ("swift generic helper", ".swift", SWIFT3,
     (6, 6, "\nprivate func wait<T: Equatable>(for value: @autoclosure () -> T, _ other: T) async {\n"
             "  while value() != other { await Task.yield() }\n}\n")),
    ("swift st tags", ".swift", SWIFT4,
     (7, 7, "\nextension Tag {\n  @Tag static var slow: Self\n}\n")),
    ("swift st zip args", ".swift", SWIFT4,
     (6, 6, "\n  @Test(\"Sizes\", arguments: zip([1, 2], [\"a\", \"b\"]))\n  func sizes(value: Int, text: String) {\n"
             "    #expect(title(value) == text)\n  }\n")),
    ("swift st backtick name", ".swift", SWIFT4,
     (6, 6, "\n  @Test func `shows a title`() {\n    #expect(title() == 2)\n  }\n")),
    ("swift st arg row", ".swift",
     "import Testing\n\nstruct TitleTests {\n  @Test(arguments: [\n    1,\n    2,\n  ])\n  func showsTitle(value: Int) {\n"
     "    #expect(title() == 1)\n  }\n}\n",
     (6, 6, "    3,\n")),
    ("swift raw json", ".swift", SWIFT3,
     (5, 5, "\n  func testB() throws {\n    let json = #\"{\"a\": 1}\"#\n    XCTAssertEqual(try decode(json), 1)\n  }\n")),
    ("kt companion", ".kt", KOTLIN2,
     (1, 1, "  companion object {\n    private const val SIZE = 2\n  }\n\n")),
    ("kt companion methodsource", ".kt", KOTLIN2,
     (5, 5, "\n  @ParameterizedTest\n  @MethodSource(\"rows\")\n  fun b(size: Int) {\n    assertEquals(size, title())\n  }\n\n"
             "  companion object {\n    @JvmStatic\n    fun rows() = listOf(1, 2)\n  }\n")),
    ("kt valueSource", ".kt", KOTLIN2,
     (5, 5, "\n  @ParameterizedTest\n  @ValueSource(ints = [1, 2])\n  fun b(size: Int) {\n    assertEquals(size, title())\n  }\n")),
    ("kt private val list", ".kt", KOTLIN2,
     (1, 1, "  private val rows = listOf(1, 2)\n\n")),
    ("kt private val obj", ".kt", KOTLIN2,
     (1, 1, "  private val api = FakeApi(size = 1)\n\n")),
    ("kt fake class", ".kt", KOTLIN2,
     (6, 6, "\nprivate class FakeApi(private val size: Int = 1) : Api {\n  var calls = 0\n\n"
             "  override suspend fun load(): List<Int> {\n    calls++\n    return listOf(size)\n  }\n}\n")),
    ("kt nested inner", ".kt", KOTLIN2,
     (5, 5, "\n  @Nested\n  inner class WhenEmpty {\n    @Test\n    fun b() {\n      assertEquals(1, title())\n    }\n  }\n")),
    ("kt raw json", ".kt", KOTLIN2,
     (5, 5, "\n  @Test\n  fun b() {\n    val json = \"\"\"{\"a\": \"$size\"}\"\"\"\n    assertEquals(1, parse(json))\n  }\n")),
    ("java methodsource", ".java", JAVA2,
     (5, 5, "\n    @ParameterizedTest\n    @MethodSource(\"rows\")\n    void b(int a, String b) {\n"
             "        assertEquals(b, title(a));\n    }\n\n    static Stream<Arguments> rows() {\n"
             "        return Stream.of(Arguments.of(1, \"a\"), Arguments.of(2, \"b\"));\n    }\n")),
    ("java nested", ".java", JAVA2,
     (5, 5, "\n    @Nested\n    @DisplayName(\"when empty\")\n    class WhenEmpty {\n        @BeforeEach\n"
             "        void prepare() {\n            clear();\n        }\n\n        @Test\n        void b() {\n"
             "            assertEquals(1, title());\n        }\n    }\n")),
    ("java private static final", ".java", JAVA2,
     (1, 1, "    private static final int SIZE = 2;\n\n")),
    ("java static import", ".java",
     "import static org.junit.Assert.assertEquals;\n\nclass ATest {\n    @Test\n    void a() {\n        assertEquals(1, title());\n"
     "    }\n}\n",
     (1, 1, "import static org.junit.Assert.assertTrue;\nimport java.util.List;\n")),
    ("java generic private helper", ".java", JAVA2,
     (5, 5, "\n    @Test\n    void b() {\n        assertEquals(1, first(List.of(1)));\n    }\n\n"
             "    private static <T> T first(List<T> rows) {\n        return rows.get(0);\n    }\n")),
    ("cs inline data row on old", ".cs",
     "public class ATests\n{\n    [Theory]\n    [InlineData(1, 2)]\n    public void Shows()\n    {\n"
     "        Assert.Equal(1, Title());\n    }\n}\n",
     (4, 4, "    [InlineData(2, 3)]\n")),
    ("cs testcase row on old", ".cs",
     "public class ATests\n{\n    [TestCase(1, 2)]\n    public void Shows()\n    {\n        Assert.Equal(1, Title());\n    }\n}\n",
     (3, 3, "    [TestCase(2, 3)]\n")),
    ("go t.Run table", ".go", GO,
     (10, 10, "\nfunc TestB(t *testing.T) {\n\ttests := map[string]struct {\n\t\tin   int\n\t\twant string\n\t}{\n"
             "\t\t\"a\": {in: 1, want: \"a\"},\n\t}\n\tfor name, tc := range tests {\n\t\tt.Run(name, func(t *testing.T) {\n"
             "\t\t\tif got := Title(tc.in); got != tc.want {\n\t\t\t\tt.Errorf(\"got %q, want %q\", got, tc.want)\n\t\t\t}\n"
             "\t\t})\n\t}\n}\n")),
    ("go helper t.Helper", ".go", GO,
     (10, 10, "\nfunc newServer(t *testing.T) *httptest.Server {\n\tt.Helper()\n\tsrv := httptest.NewServer(nil)\n"
             "\tt.Cleanup(srv.Close)\n\treturn srv\n}\n")),
    ("go stub type", ".go", GO,
     (10, 10, "\ntype stub struct {\n\tcalls int\n}\n\nfunc (s *stub) Load() int {\n\ts.calls++\n\treturn 1\n}\n")),
    ("go import yaml.v3", ".go",
     "package app\n\nimport (\n\t\"testing\"\n)\n\nfunc TestA(t *testing.T) {\n\tgot := Title()\n\tif got != 1 {\n"
     "\t\tt.Fatal(got)\n\t}\n}\n",
     (4, 4, "\n\t\"gopkg.in/yaml.v3\"\n")),
    ("go var errX", ".go", GO,
     (3, 3, "\nvar errMissing = errors.New(\"missing\")\n")),
    ("go context cancel", ".go", GO,
     (10, 10, "\nfunc TestB(t *testing.T) {\n\tctx, cancel := context.WithCancel(context.Background())\n\tdefer cancel()\n"
             "\tif err := Load(ctx); err != nil {\n\t\tt.Fatal(err)\n\t}\n}\n")),
    ("rs rstest", ".rs", RUST,
     (8, 8, "\n    #[rstest]\n    #[case(1, 2)]\n    #[case(2, 3)]\n    fn more(#[case] a: i32, #[case] b: i32) {\n"
             "        assert_eq!(title(a), b);\n    }\n")),
    ("rs raw json", ".rs", RUST,
     (8, 8, "\n    #[test]\n    fn more() {\n        let row: Row = parse(r#\"{\"a\": 1}\"#);\n        assert_eq!(row.a, 1);\n"
             "    }\n")),
    ("rs should_panic new", ".rs", RUST,
     (8, 8, "\n    #[test]\n    #[should_panic(expected = \"empty\")]\n    fn more() {\n        title(0);\n    }\n")),
    ("rs impl stub", ".rs", RUST,
     (3, 3, "\n    struct Stub;\n\n    impl Api for Stub {\n        fn load(&self) -> i32 {\n            1\n        }\n    }\n")),
    ("rs match in test", ".rs", RUST,
     (8, 8, "\n    #[test]\n    fn more() {\n        match load() {\n            Ok(row) => assert_eq!(row, 1),\n"
             "            Err(error) => panic!(\"{error}\"),\n        }\n    }\n")),
    ("rb rspec context", ".rb", RUBY,
     (4, 4, "\n  context 'when empty' do\n    let(:rows) { [] }\n\n    before { clear }\n\n    it 'b' do\n"
             "      expect(title).to be_nil\n    end\n  end\n")),
    ("rb rspec subject describe", ".rb", RUBY,
     (4, 4, "\n  describe '#size' do\n    subject { title.size }\n\n    it { is_expected.to eq(1) }\n  end\n")),
    ("rb rspec raise_error", ".rb", RUBY,
     (4, 4, "\n  it 'b' do\n    expect { title(0) }.to raise_error(ArgumentError)\n  end\n")),
    ("rb %w", ".rb", RB,
     (5, 5, "\n  def test_b\n    assert_equal %w[a b], rows\n  end\n")),
    ("rb assert_raises", ".rb", RB,
     (5, 5, "\n  def test_b\n    assert_raises(ArgumentError) { title(0) }\n  end\n")),
    ("snap snap new", ".snap", SNAPSHOT,
     (0, 0, "// Jest Snapshot v1, https://goo.gl/fbAQLP\n\n"),
     (3, 3, "\nexports[`b 1`] = `\"a\"`;\n")),
    ("sw new test between two", ".swift",
     SWIFT4, ins(SWIFT4,"#expect","  }\n  @Test(.disabled()) func later() {\n")),
    ("go import in the group", ".go", G, ins(G,"<\"testing\"","	\"strings\"\n")),
    ("go import in the group + new test", ".go",
     G, ins(G,"<\"testing\"","	\"strings\"\n")+"\nfunc TestB(t *testing.T) {\n	if !strings.Contains(Name(), \"a\") {\n		t.Fatal()\n	}\n}\n"),
    ("py multi-line import grows", ".py", ML, ins(ML,"    alpha","    subtitle,\n")),
    ("js multi-line import grows", ".js", JM, ins(JM,"  alpha","  subtitle,\n")),
    ("rb new minitest test", ".rb", RB, ins(RB,"  end","\n  def test_b\n    assert_equal 2, size\n  end\n")),
    ("rb rails test 'x' do", ".rb", RB, ins(RB,"  end","\n  test \"b\" do\n    assert_equal 2, size\n  end\n")),
    ("py module constant + new test", ".py", P, ins(P,"from app","\nROWS = [1, 2]\n")),
    ("py from __future__", ".py", P,"from __future__ import annotations\n"+P),
    ("py helper named like a word in an old text", ".py",
     P.replace("title(), 1)","title(), 1, \"rows differ\")"),ins(P.replace("title(), 1)","title(), 1, \"rows differ\")"),"class A","    def rows(self):\n        return []\n\n")),
    ("py async with", ".py",
     P,P+"\n    async def test_c(self):\n        async with title() as x:\n            self.assertTrue(x)\n"),
    ("py assertLogs", ".py",
     P,P+"\n    def test_c(self):\n        with self.assertLogs() as logs:\n            title()\n        self.assertIn(\"a\", logs.output)\n"),
    ("pw new test", ".ts",
     PW,PW+"\ntest('b', async ({ page }) => {\n  await expect(page.locator('h1')).toHaveText('1')\n})\n"),
    ("pw test.describe", ".ts",
     PW,PW+"\ntest.describe('more', () => {\n  test('b', async ({ page }) => {\n    await expect(page.locator('h1')).toHaveText('1')\n  })\n})\n"),
    ("js it.skipIf new", ".js",
     SCRIPT2, ins(SCRIPT2,"  })","\n  it.each`\n    a | b\n    ${1} | ${2}\n  `('b $a', ({ a, b }) => {\n    expect(title(a)).toBe(b)\n  })\n")),
    ("js new test with trailing timeout", ".js",
     SCRIPT2, ins(SCRIPT2,"  })","\n  it('b', async () => {\n    expect(title()).toBe(1)\n  }, 10000)\n")),
    ("sw private extension", ".swift",
     SWIFT3,SWIFT3+"\nprivate extension String {\n  var short: String { self }\n}\n"),
    ("sw new tests class", ".swift",
     SWIFT3,SWIFT3+"\nfinal class BTests: XCTestCase {\n  func testB() {\n    XCTAssertEqual(1, 1)\n  }\n}\n"),
    ("sw private helper static let", ".swift", SWIFT4, ins(SWIFT4,"struct","  private static let size = 2\n\n")),
    ("rust lifetime helper", ".rs",
     RUST, ins(RUST,"use super","\n    fn first<'a>(rows: &'a [i32]) -> &'a i32 {\n        &rows[0]\n    }\n")),
    ("rust use new", ".rs", RUST, ins(RUST,"use super","    use std::collections::HashMap;\n")),
    ("py override inherited other file", ".py", INH2, INH2+"\n    def test_size(self):\n        pass\n"),
    ("py comment only", ".py", P, ins(P,"def test_a","        # Compares both\n")),
    ("py expectedFailure on new class only", ".py", P, P+"\n@unittest.expectedFailure\nclass B(A):\n    pass\n"),
    ("js afterEach in new describe", ".js",
     J, J+"\ndescribe('y', () => {\n  afterEach(() => vi.restoreAllMocks())\n  it('b', () => { expect(1).toBe(1) })\n})\n"),
    ("rb constants", ".rb", RB, ins(RB, "class", "  SIZES = { small: 1, \"large\" => [2, :wide] }.freeze\n  Row = Struct.new(:name)\n\n")),
    ("rb new test after the old one", ".rb", RB, ins(RB, "  end", "\n  def test_b\n    assert_equal 2, size\n  end\n")),
    ("js assignment in a new test", ".js", JA, JA + "\ntest('b', () => {\n  const box = {}\n  box.size = 1\n  expect(box.size).toBe(1)\n})\n"),
]
BAD = [
    ("rb lone private", ".rb", MINI,
     (3, 3, "  private\n    def helper; end\n\n")),
    ("ts @ts-ignore in old test", ".ts",
     "import { title } from './title'\n\ndescribe('x', () => {\n  test('a', () => {\n    expect(title(1, 2)).toBe(1)\n  })\n})\n",
     (4, 4, "    // @ts-ignore\n")),
    ("py P1 method added to an old fake (with base)", ".py",
     "import unittest\nfrom app import Store, sync\n\nclass FakeStore(Store):\n    def load(self):\n        return [1]\n\n"
     "class A(unittest.TestCase):\n    def test_sync(self):\n        self.assertEqual(sync(FakeStore()), \"saved\")\n",
     (7, 7, "    def save(self, rows):\n        self.rows = rows\n        return True\n\n"),
     (10, 10, "\n    def test_save_keeps_rows(self):\n        store = FakeStore()\n        store.save([2])\n"
             "        self.assertEqual(store.rows, [2])\n")),
    ("py P3 old decorator that raises SkipTest", ".py",
     "import shutil\nimport unittest\nfrom app import title\n\ndef requires(tool):\n    if shutil.which(tool) is None:\n"
     "        raise unittest.SkipTest(tool + \" is missing\")\n    return lambda test: test\n\nclass A(unittest.TestCase):\n"
     "    @requires(\"ls\")\n    def test_a(self):\n        self.assertEqual(title(), 1)\n",
     (13, 13, "\n    @requires(\"ffmpeg-xyz\")\n    def test_b(self):\n        self.assertTrue(title())\n")),
    ("py P4 old class with patching constructor made at load", ".py",
     "import unittest\nimport app\n\nclass FakeTitle:\n    def __init__(self, value):\n        app.title = lambda: value\n\n"
     "class A(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(app.title(), 1)\n\n    def test_b(self):\n"
     "        FakeTitle(3)\n        self.assertEqual(app.title(), 3)\n",
     (6, 6, "\nONE = FakeTitle(1)\n")),
    ("rb R1 stub class reopens the class of the app", ".rb",
     "require 'minitest/autorun'\n\nclass SizeTest < Minitest::Test\n  def test_size\n    assert_equal 1, total\n  end\nend\n",
     (1, 1, "\nclass Loader\n  def rows\n    [1]\n  end\nend\n")),
    ("rb R3 top-level def reaches every object", ".rb",
     "require 'minitest/autorun'\n\nclass SizeTest < Minitest::Test\n  def test_size\n    assert_equal 1, total\n  end\nend\n",
     (1, 1, "\ndef helper_rows\n  1\nend\n")),
    ("rb R4 method added to an old fake", ".rb",
     "require 'minitest/autorun'\n\nclass FakeApi < Api\n  def load\n    [1]\n  end\nend\n\nclass SyncTest < Minitest::Test\n"
     "  def test_sync\n    assert_equal 1, sync(FakeApi.new)\n  end\nend\n",
     (5, 5, "  end\n\n  def save\n    true\n"),
     (13, 13, "\nclass SaveTest < Minitest::Test\n  def test_save\n    assert FakeApi.new.save\n  end\nend\n")),
    ("py enum grows, used by new test", ".py",
     "import unittest\nfrom enum import Enum\nfrom app import title\n\nclass Kind(Enum):\n    A = 1\n\n"
     "class A(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(title(), len(Kind))\n",
     (6, 6, "    B = 2\n"),
     (10, 10, "\n    def test_b(self):\n        self.assertEqual(Kind.B.value, 2)\n")),
    ("py dataclass grows", ".py",
     "import unittest\nfrom dataclasses import dataclass\nfrom app import title\n\n@dataclass\nclass Row:\n    a: int = 1\n\n"
     "class A(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(title(), str(Row()))\n",
     (7, 7, "    b: int = 2\n"),
     (11, 11, "\n    def test_b(self):\n        self.assertEqual(Row().b, 2)\n")),
    ("go String on an app type", ".go",
     "package app\n\nimport \"testing\"\n\nfunc TestA(t *testing.T) {\n\tgot := Load()\n"
     "\tif diff := cmp.Diff(want(), got); diff != \"\" {\n\t\tt.Fatal(diff)\n\t}\n}\n",
     (10, 10, "\nfunc (r Row) String() string { return \"row\" }\n")),
    ("rs impl Drop for app type", ".rs", RUST,
     (3, 3, "\n    impl Drop for Row {\n        fn drop(&mut self) {}\n    }\n")),
    ("tsx jsx pragma", ".tsx", SCRIPT2,
     (0, 0, "/** @jsxImportSource preact */\n")),
    ("js const of old class with constructor", ".js",
     "import * as app from './app'\n\nclass FakeTitle {\n  constructor(value) {\n    app.title = () => value\n  }\n}\n\n"
     "describe('x', () => {\n  test('a', () => {\n    expect(app.title()).toBe(1)\n  })\n})\n",
     (13, 13, "\nconst one = new FakeTitle(1)\n")),
    ("swift method in old fake", ".swift",
     "import XCTest\n@testable import App\n\nfinal class FakeStore: Store {\n  func load() -> [Int] { [1] }\n}\n\n"
     "final class SyncTests: XCTestCase {\n  func testSync() {\n    XCTAssertEqual(sync(FakeStore()), \"saved\")\n  }\n}\n",
     (5, 5, "\n  func save(_ rows: [Int]) -> Bool { true }\n")),
    ("java method in old fake (used)", ".java",
     "class SyncTest {\n    static class FakeStore extends Store {\n        List<Integer> load() { return List.of(1); }\n    }\n\n"
     "    @Test\n    void syncs() {\n        assertEquals(\"saved\", sync(new FakeStore()));\n    }\n}\n",
     (3, 3, "\n        boolean save(List<Integer> rows) { return true; }\n"),
     (9, 9, "\n    @Test\n    void saves() {\n        assertTrue(new FakeStore().save(List.of(1)));\n    }\n")),
    ("cs method in old fake", ".cs",
     "class SyncTest {\n    private class FakeStore : Store {\n        List<Integer> load() { return List.of(1); }\n    }\n\n"
     "    [Fact]\n    public void Syncs() {\n        Assert.Equal(\"saved\", sync(new FakeStore()));\n    }\n}\n",
     (3, 3, "\n        public bool Save(List<int> rows) { return true; }\n")),
    ("go method in old fake", ".go",
     "package app\n\nimport \"testing\"\n\ntype fakeStore struct{}\n\nfunc (f *fakeStore) Load() int { return 1 }\n\n"
     "func TestA(t *testing.T) {\n\tif Sync(&fakeStore{}) != 1 {\n\t\tt.Fatal()\n\t}\n}\n",
     (13, 13, "\nfunc (f *fakeStore) Save(n int) error { return nil }\n")),
    ("swift CustomStringConvertible", ".swift", SWIFT3,
     (6, 6, "\nextension Title: CustomStringConvertible {\n  var description: String { \"1\" }\n}\n")),
    ("ts test.skip('reason') no body", ".ts", PW,
     (1, 1, "\ntest.skip('not ready yet')\n")),
    ("ts test.skip('a','b')", ".ts", PW,
     (1, 1, "\ntest.skip('CI', 'not ready yet')\n")),
    ("ts test.fixme(true)", ".ts", PW,
     (1, 1, "\ntest.fixme(true, 'later')\n")),
    ("java @Mock field + test", ".java",
     "@ExtendWith(MockitoExtension.class)\nclass CartTest {\n    @Mock\n    private Store store;\n\n    @InjectMocks\n"
     "    private Cart cart;\n\n    @Test\n    void adds() {\n        cart.add(1);\n        verify(store).save(1);\n    }\n}\n",
     (8, 8, "    @Mock\n    private Clock clock;\n\n")),
    ("ts method in old class", ".ts",
     "import { render, screen } from '@testing-library/react'\nimport userEvent from '@testing-library/user-event'\n"
     "import { describe, expect, it, vi } from 'vitest'\nimport { Cart } from './Cart'\n\nclass FakeStore extends Store {\n"
     "  load() {\n    return 1\n  }\n}\n\ndescribe('Cart', () => {\n  beforeEach(() => {\n    vi.clearAllMocks()\n  })\n\n"
     "  it('shows the size', () => {\n    render(<Cart size={1} />)\n    expect(screen.getByText('1')).toBeInTheDocument()\n  })\n"
     "})\n",
     (8, 8, "  }\n\n  save() {\n    return true\n")),
    ("rb constant of the app", ".rb", RB, ins(RB, "minitest/autorun", "LIMIT = 1\n")),
    ("rb module of the app", ".rb", MINI,
     (7, 7, "\nmodule Rows\n  def self.build\n    [1]\n  end\nend\n")),
    ("js second statement by indentation", ".js", NODE,
     (6, 6, "\nclass Fake { x = 1; }\n  it.each([api.fake()])(\"b\", () => {});\n")),
    ("js second statement behind an arrow", ".js", NODE,
     (6, 6, "\nconst other = () => 1\n  it.each([api.fake()])(\"b\", () => {});\n")),
    ("ts second statement behind a type", ".ts", NODE,
     (6, 6, "\ntype Row = { size: number }\n  test.skip();\n")),
    ("kt init behind a data class", ".kt", KT,
     (5, 5, "\n  private data class Row(val size: Int)\n    init { App.fake() }\n")),
    ("kt init behind a function", ".kt", KT,
     (5, 5, "\n  private fun rows() = listOf(1)\n    init { App.fake() }\n")),
    ("ts test.skip(true) top", ".ts", PW,
     (1, 1, "\ntest.skip(true, 'later')\n")),
    ("ts test.skip() top", ".ts", PW,
     (1, 1, "\ntest.skip()\n")),
    ("ts test.skip(cond fn)", ".ts", PW,
     (1, 1, "\ntest.skip(({ browserName }) => browserName !== 'chromium', 'Chromium only')\n")),
    ("ts test.skip in old describe", ".ts", SCRIPT2,
     (3, 3, "  test.skip(isCI, 'slow on CI')\n\n")),
    ("py nested class body raises", ".py", PYTHON2,
     (10, 10, "\nclass B(unittest.TestCase):\n    class Inner:\n        raise unittest.SkipTest('later')\n")),
    ("py nested class body patch", ".py", PYTHON2,
     (10, 10, "\nclass B(unittest.TestCase):\n    class Api:\n        patch('app.title', return_value=1).start()\n")),
    ("py deco in new class", ".py", PYTHON2,
     (10, 10, "\nclass B(unittest.TestCase):\n    @app.install\n    def helper(self):\n        pass\n")),
    ("py default in new class", ".py", PYTHON2,
     (10, 10, "\nclass B(unittest.TestCase):\n    def helper(self, x=patch('app.title', return_value=1).start()):\n        pass\n")),
    ("py annotation", ".py", PYTHON2,
     (10, 10, "\ndef helper(x: patch('app.title', return_value=1).start()):\n    pass\n")),
    ("py class init skip const", ".py", PYTHON2,
     (10, 10, "\nclass Later:\n    def __init__(self):\n        raise unittest.SkipTest('x')\n\nLATER = Later()\n")),
    ("py new decorator raising SkipTest", ".py", PYTHON2,
     (10, 10, "\ndef needs_net(test):\n    if not NET:\n        raise unittest.SkipTest('x')\n    return test\n\n"
             "class B(unittest.TestCase):\n    @needs_net\n    def test_n(self):\n        self.assertTrue(1)\n")),
    ("py init_subclass", ".py", PYTHON2,
     (10, 10, "\nclass Q:\n    def __init_subclass__(cls):\n        t = A\n        t.test_a = None\n\nclass R(Q):\n    pass\n")),
    ("py fixture may override conftest", ".py", PYTEST,
     (20, 20, "\n@pytest.fixture\ndef event_loop():\n    return 1\n\ndef test_x(event_loop):\n    assert event_loop\n")),
    ("py alias base override", ".py",
     "import unittest\nfrom app import size\n\nclass Base(unittest.TestCase):\n    n = 1\n\n    def test_size(self):\n"
     "        self.assertEqual(size(self.n), self.n)\n\nKind = Base\n\nclass Big(Kind):\n    n = 100\n\n    def test_other(self):\n"
     "        self.assertTrue(size(1))\n",
     (16, 16, "\n    def test_size(self):\n        pass\n")),
    ("java wrapped extends override", ".java",
     "class BaseTest {\n    @Test\n    void size() {\n        assertEquals(1, load());\n    }\n}\n\nclass BigTest\n"
     "        extends BaseTest {\n    @Test\n    void other() {\n        assertEquals(1, title());\n    }\n}\n",
     (10, 10, "    void size() {\n        assertEquals(1, 1);\n    }\n\n    @Test\n")),
    ("java same-line extends override", ".java",
     "class BaseTest {\n    @Test\n    void size() {\n        assertEquals(1, load());\n    }\n}\n\n"
     "class BigTest extends BaseTest {\n    @Test\n    void other() {\n        assertEquals(1, title());\n    }\n}\n",
     (9, 9, "    void size() {\n        assertEquals(1, 1);\n    }\n\n    @Test\n")),
    ("rb module include override", ".rb",
     "require 'minitest/autorun'\nmodule SharedTests\n  def test_size\n    assert_equal 1, size\n  end\nend\n\n"
     "class ATest < Minitest::Test\n  include SharedTests\n\n  def test_a\n    assert_equal 1, title\n  end\nend\n",
     (10, 10, "  def test_size\n    assert true\n  end\n\n")),
    ("rb helper failures", ".rb", RB,
     (5, 5, "\n  def failures\n    []\n  end\n\n  def test_b\n    assert_empty failures\n  end\n")),
    ("rb const call no parens", ".rb", RB,
     (1, 1, "READY = App.use_fake\n")),
    ("rb const call with arg", ".rb", RB,
     (1, 1, "READY = App.fake 1\n")),
    ("rb end if side effect", ".rb", RB,
     (5, 5, "\n  def test_b; end if App.use_fake\n")),
    ("go var uppercase call", ".go", GO,
     (3, 3, "\nvar ready = SetTitle(1)\n")),
    ("go row uppercase call", ".go",
     "package app\n\nimport \"testing\"\n\nfunc TestA(t *testing.T) {\n\ttests := []struct {\n\t\tname string\n\t\twant int\n\t}{\n"
     "\t\t{\"a\", 1},\n\t}\n\tfor _, tc := range tests {\n\t\tt.Run(tc.name, func(t *testing.T) {\n"
     "\t\t\tif got := Title(tc.name); got != tc.want {\n\t\t\t\tt.Fatal(got)\n\t\t\t}\n\t\t})\n\t}\n}\n",
     (10, 10, "\t\t{\"b\", SetTitle(1)},\n")),
    ("go row first", ".go",
     "package app\n\nimport \"testing\"\n\nfunc TestA(t *testing.T) {\n\ttests := []struct {\n\t\tname string\n\t\twant int\n\t}{\n"
     "\t\t{\"a\", 1},\n\t}\n\tfor _, tc := range tests {\n\t\tt.Run(tc.name, func(t *testing.T) {\n"
     "\t\t\tif got := Title(tc.name); got != tc.want {\n\t\t\t\tt.Fatal(got)\n\t\t\t}\n\t\t})\n\t}\n}\n",
     (9, 9, "\t\t{\"b\", 2},\n")),
    ("cs field uppercase call", ".cs", SHARP,
     (2, 2, "    private static readonly bool ready = Titles.Fake(1);\n\n")),
    ("cs field uppercase call inst", ".cs", SHARP,
     (2, 2, "    private bool ready = Titles.Fake(1);\n\n")),
    ("kt companion mockk init", ".kt", KOTLIN2,
     (1, 1, "  companion object {\n    private val quiet = every { api.title() } returns 1\n  }\n\n")),
    ("kt companion call init", ".kt", KOTLIN2,
     (1, 1, "  companion object {\n    private val quiet = Titles.fake(1)\n  }\n\n")),
    ("swift static public func ==", ".swift", SWIFT3,
     (6, 6, "\nextension Title {\n  static public func == (a: Title, b: Title) -> Bool { true }\n}\n")),
    ("swift static func ==", ".swift", SWIFT3,
     (6, 6, "\nextension Title {\n  static func == (a: Title, b: Title) -> Bool { true }\n}\n")),
    ("swift row with interpolation", ".swift",
     "import Testing\n\nstruct TitleTests {\n  @Test(arguments: [\n    \"a\",\n    \"b\",\n  ])\n  func shows(value: String) {\n"
     "    #expect(title(value) == 1)\n  }\n}\n",
     (5, 5, "    \"\\(fake())\",\n")),
    ("js row with template call", ".js", EACH,
     (4, 4, "  [`${vi.spyOn(api, 'title').mockReturnValue(1)}`, 2],\n")),
    ("js row with template skip", ".js", EACH,
     (4, 4, "  [`${api.fake()}`, 2],\n")),
    ("js class static block", ".js", SCRIPT2,
     (7, 7, "\nclass Fake {\n  static {\n    vi.spyOn(api, 'title').mockReturnValue(1)\n  }\n}\n")),
    ("js class static prop", ".js", SCRIPT2,
     (7, 7, "\nclass Fake {\n  static spy = vi.spyOn(api, 'title').mockReturnValue(1)\n}\n")),
    ("js it.each load call", ".js", SCRIPT2,
     (7, 7, "\nit.each([vi.spyOn(api, 'title').mockReturnValue(1)])('b', () => {\n  expect(1).toBe(1)\n})\n")),
    ("snap snap two on a line", ".snap", SN,
     (9, 9, "\nexports[`c 1`] = `x`; exports[`a 1`] = `y`;\n")),
    ("py trial module skip", ".py", PYTHON2,
     (2, 2, "\nskip = 'later'\n")),
    ("py sorted lambda", ".py", PLAIN,
     (6, 6, "\nX = sorted([1], key=lambda x: app.fake())\n\nclass N(unittest.TestCase):\n    def test_n(self):\n"
             "        self.assertTrue(X)\n")),
    ("py sorted active", ".py", PLAIN,
     (6, 6, "\ndef key(x):\n    app.fake()\n\nX = sorted([1], key=key)\n\nclass N(unittest.TestCase):\n    def test_n(self):\n"
             "        self.assertTrue(X)\n")),
    ("py mid class", ".py", PLAIN,
     (6, 6, "\nclass Later:\n    def __init__(self):\n        app.fake()\n\nclass Mid(Later):\n    pass\n\nX = Mid()\n\n"
             "class N(unittest.TestCase):\n    def test_n(self):\n        self.assertTrue(X)\n")),
    ("py default_factory", ".py", PLAIN,
     (6, 6, "\ndef fake():\n    app.fake()\n\n@dataclass\nclass Row:\n    a: int = field(default_factory=fake)\n\nX = Row()\n\n"
             "class N(unittest.TestCase):\n    def test_n(self):\n        self.assertTrue(X)\n")),
    ("py property read", ".py", PLAIN,
     (6, 6, "\nclass Row:\n    @property\n    def a(self):\n        app.fake()\n\nX = Row()\nY = X.a\n\n"
             "class N(unittest.TestCase):\n    def test_n(self):\n        self.assertTrue(X, Y)\n")),
    ("py ids", ".py", PLAIN,
     (6, 6, "\ndef ids(x):\n    app.fake()\n\n@pytest.mark.parametrize('a', [1], ids=ids)\ndef test_n(a):\n    assert a\n")),
    ("py ids lambda", ".py", PLAIN,
     (6, 6, "\n@pytest.mark.parametrize('a', [1], ids=lambda x: app.fake())\ndef test_n(a):\n    assert a\n")),
    ("js new Fake", ".js", NODE,
     (6, 6, "\nclass Fake {\n  constructor() {\n    vi.spyOn(api, \"load\");\n  }\n}\n\nconst fake = new Fake();\n")),
    ("js new Fake no parens", ".js", NODE,
     (6, 6, "\nclass Fake {\n  constructor() {\n    vi.spyOn(api, \"load\");\n  }\n}\n\nconst fake = new Fake;\n")),
    ("js new Fake field", ".js", NODE,
     (6, 6, "\nclass Fake {\n  x = vi.spyOn(api, \"load\");\n}\n\nconst fake = new Fake();\n")),
    ("js new Mid", ".js", NODE,
     (6, 6, "\nclass Fake {\n  constructor() {\n    vi.spyOn(api, \"load\");\n  }\n}\n\nclass Mid extends Fake {}\n\n"
             "const fake = new Mid();\n")),
    ("js static get", ".js", NODE,
     (6, 6, "\nclass Fake {\n  static get x() {\n    return vi.spyOn(api, \"load\");\n  }\n}\n\nconst fake = Fake.x;\n")),
    ("js tagged", ".js", NODE,
     (6, 6, "\nfunction fake() {\n  vi.spyOn(api, \"load\");\n}\n\nconst x = fake`a`;\n")),
    ("js tagged title", ".js", NODE,
     (6, 6, "\nfunction fake() {\n  vi.spyOn(api, \"load\");\n}\n\ntest(fake`a`, () => {\n  expect(1).toBe(1);\n});\n")),
    ("js title line 2", ".js", NODE,
     (6, 6, "\ntest(\n  `${vi.spyOn(api, \"load\")}`,\n  () => {\n    expect(1).toBe(1);\n  },\n);\n")),
    ("js title after", ".js", NODE,
     (6, 6, "\ntest(\"b\", () => {\n  expect(1).toBe(1);\n}, {\n  tag: `${vi.spyOn(api, \"load\")}`,\n});\n")),
    ("js test.use templ", ".js", NODE,
     (6, 6, "\ndescribe(\"b\", () => {\n  test.use({ a: `${vi.spyOn(api, \"load\")}` });\n  test(\"c\", () => {\n"
             "    expect(1).toBe(1);\n  });\n});\n")),
    ("js row new Fake", ".js", NODE,
     (6, 6, "\nclass Fake {\n  constructor() {\n    vi.spyOn(api, \"load\");\n  }\n}\n\ntest.each([\n  [new Fake()],\n"
             "])(\"b\", (a) => {\n  expect(a).toBe(1);\n});\n")),
    ("rb title interp", ".rb", MINI,
     (7, 7, "\ndescribe \"b\" do\n  it \"a #{App.fake}\" do\n    assert_equal 1, App.title\n  end\nend\n")),
    ("rb describe interp", ".rb", MINI,
     (7, 7, "\ndescribe \"b #{App.fake}\" do\n  it \"a\" do\n    assert_equal 1, App.title\n  end\nend\n")),
    ("rb self.inherited", ".rb", MINI,
     (7, 7, "\nclass Base\n  def self.inherited(kind)\n    App.fake\n  end\nend\n\nclass Kid < Base\nend\n")),
    ("rb self.included", ".rb", MINI,
     (7, 7, "\nmodule Base\n  def self.included(kind)\n    App.fake\n  end\nend\n\nclass Kid\n  include Base\nend\n")),
    ("rb class << self", ".rb", MINI,
     (7, 7, "\nclass Base\n  class << self\n    def inherited(kind)\n      App.fake\n    end\n  end\nend\n\nclass Kid < Base\n"
             "end\n")),
    ("rb const default", ".rb", MINI,
     (7, 7, "\nclass Base\n  X = [App.fake]\nend\n")),
    ("cs module init", ".cs", XUNIT,
     (8, 8, "\npublic class Start\n{\n    [ModuleInitializer]\n    internal static void Go()\n    {\n        App.Fake();\n    }\n"
             "}\n")),
    ("cs field new", ".cs", XUNIT,
     (7, 7, "\n    private readonly Fake fake = new Fake();\n"),
     (8, 8, "\npublic class Fake\n{\n    public Fake()\n    {\n        App.Fake();\n    }\n}\n")),
    ("swift field new", ".swift", XC,
     (6, 6, "\n    private let fake = Fake()\n"),
     (7, 7, "\nprivate final class Fake {\n    init() {\n        App.fake()\n    }\n}\n")),
    ("swift field new field", ".swift", XC,
     (6, 6, "\n    private let fake = Fake()\n"),
     (7, 7, "\nprivate final class Fake {\n    let x = App.fake()\n}\n")),
    ("kt field new", ".kt", KOTLIN2,
     (5, 5, "\n  private val fake = Fake()\n"),
     (6, 6, "\nprivate class Fake {\n  init {\n    App.fake()\n  }\n}\n")),
    ("kt field new head", ".kt", KOTLIN2,
     (5, 5, "\n  private val fake = Fake()\n"),
     (6, 6, "\nprivate class Fake(val x: Int = App.fake())\n")),
    ("java field new", ".java", JUNIT,
     (5, 5, "\n  private final Fake fake = new Fake();\n"),
     (6, 6, "\nclass Fake {\n  Fake() {\n    App.fake();\n  }\n}\n")),
    ("java field new block", ".java", JUNIT,
     (5, 5, "\n  private final Fake fake = new Fake();\n"),
     (6, 6, "\nclass Fake {\n  {\n    App.fake();\n  }\n}\n")),
    ("java field new static", ".java", JUNIT,
     (5, 5, "\n  private final Fake fake = new Fake();\n"),
     (6, 6, "\nclass Fake {\n  static {\n    App.fake();\n  }\n}\n")),
    ("rs ctor", ".rs", RUST2,
     (4, 4, "\nmod start {\n    #[ctor::ctor]\n    fn go() {\n        app::fake();\n    }\n}\n")),
    ("py backslash or", ".py", P, ins(P,"<self.assertEqual(title(), 1)","        assert True or \\\n")),
    ("py lambda backslash", ".py", P, ins(P,"<self.assertEqual(title(), 1)","        check = lambda: \\\n")),
    ("js arrow", ".js", SCRIPT2, ins(SCRIPT2,"<expect(title","    const check = () =>\n")),
    ("js ||", ".js", SCRIPT2, ins(SCRIPT2,"<expect(title","    const ok = true ||\n")),
    ("sw ternary", ".swift", SWIFT3, ins(SWIFT3,"<XCTAssertEqual","    let ok: Void = true ? () :\n")),
    ("java runnable", ".java", JAVA2, ins(JAVA2,"<assertEquals","        Runnable check = () ->\n")),
    ("cs action", ".cs", SHARP, ins(SHARP,"<Assert.Equal","        Action check = () =>\n")),
    ("rust closure", ".rs", RUST, ins(RUST,"<assert_eq","        let check = ||\n")),
    ("kt if else", ".kt", KOTLIN2, ins(KOTLIN2,"<assertEquals","    val ok = if (true) Unit else\n")),
    ("rb ||", ".rb", RUBY, ins(RUBY,"<expect(","    ok = true ||\n")),
    ("go", ".go", GO, ins(GO,"<if got","	ok := true ||\n")),
    ("py asyncSetUp", ".py",
     A, ins(A,"class A","    async def asyncSetUp(self):\n        self.skipTest('later')\n\n")),
    ("rb def run", ".rb", RB, ins(RB,"class ATest","  def run\n    self\n  end\n\n")),
    ("rb def assert", ".rb", RB, ins(RB,"class ATest","  def assert(*)\n    true\n  end\n\n")),
    ("rb self.runnable", ".rb", RB, ins(RB,"class ATest","  def self.runnable_methods\n    []\n  end\n\n")),
    ("java @Rule method", ".java",
     JAVA2, ins(JAVA2,"class ATest","    @Rule\n    public TestRule quiet() {\n        return (base, about) -> new Statement() { public void evaluate() {} };\n    }\n\n")),
    ("kt @get:Rule", ".kt",
     KOTLIN2, ins(KOTLIN2,"class ATest","  @Rule\n  fun quiet() = TestRule { base, about -> object : Statement() { override fun evaluate() {} } }\n\n")),
    ("cs InitializeAsync", ".cs",
     SHARP, ins(SHARP,"{","    public Task InitializeAsync()\n    {\n        Titles.Fake(1);\n    }\n\n")),
    ("py patch start", ".py",
     P, ins(P,"def test_a","        stub = patch(__name__ + \".title\", return_value=1).start()\n")),
    ("js spyOn local", ".js",
     SCRIPT2, ins(SCRIPT2,"test('a'","    const spy = vi.spyOn(api, 'title').mockReturnValue(1)\n")),
    ("js spyOn top", ".js",
     SCRIPT2, ins(SCRIPT2,"import","const spy = jest.spyOn(api, 'title').mockReturnValue(1)\n")),
    ("js describe spy", ".js",
     SCRIPT2, SCRIPT2+"\ndescribe('y', () => {\n  jest.spyOn(api, 'title').mockReturnValue(1)\n})\n"),
    ("java mockStatic", ".java", JAVA2, ins(JAVA2,"<assertEquals","        var fake = mockStatic(Titles.class);\n")),
    ("kt mockk", ".kt", KOTLIN2, ins(KOTLIN2,"<assertEquals","    val fake = every { api.title() } returns 1\n")),
    ("rb allow", ".rb", RUBY, ins(RUBY,"it 'a'","    fake = allow(self).to receive(:title).and_return(1)\n")),
    ("snap line in old entry", ".snap", SN, SN.replace("  <li>1</li>\n","  <li>1</li>\n  <li>Error</li>\n")),
    ("snap two lines", ".snap", SN, SN.replace("<b>1</b>\n","<b>1</b>\n<b>undefined</b>\n")),
    ("py override inherited same file", ".py", INH, INH+"\n    def test_size(self):\n        pass\n"),
    ("py helper skip", ".py",
     P, ins(ins(P,"class A","    def needs_display(self):\n        self.skipTest(\"no display\")\n\n"),"def test_a","        ready = self.needs_display()\n")),
    ("sw helper skip", ".swift",
     SWIFT3, ins(ins(SWIFT3,"final class","  func needsDisplay() throws {\n    throw XCTSkip(\"no display\")\n  }\n\n"),"func testA","    let ready: Void = try needsDisplay()\n")),
    ("go helper skip", ".go",
     GO, ins(GO,"func TestA","	ready := needsDisplay(t)\n")+"\nfunc needsDisplay(t *testing.T) bool {\n	t.Skip(\"no display\")\n	return true\n}\n"),
    ("kt helper", ".kt",
     KOTLIN2, ins(ins(KOTLIN2,"class ATest","  private fun display() = assumeTrue(false)\n\n"),"fun a()","    val ready = display()\n")),
    ("rust use group", ".rs", RUST, ins(RUST,"use super","    use crate::fakes::{title, make};\n")),
    ("rust use single", ".rs", RUST, ins(RUST,"use super","    use crate::fakes::title;\n")),
    ("kt member extension", ".kt", KE, ins(KE,"class ATest","  private fun Title.label() = \"1\"\n\n")),
    ("go example comment", ".go", GE, ins(GE,"// Output","\n	// Shows the title.\n")),
    ("pytest autouse nested", ".py",
     PT, ins(PT,"from app","\n@pytest.fixture(params=(1,), autouse=True)\ndef quiet():\n    pytest.skip(\"later\")\n")),
    ("pytest autouse plain", ".py",
     PT, ins(PT,"from app","\n@pytest.fixture(autouse=True)\ndef quiet():\n    pytest.skip(\"later\")\n")),
    ("sw raw string", ".swift",
     SWIFT3, ins(ins(SWIFT3,"XCTAssertEqual","    let after = \"*/ //\"\n"),"func testA","    let before = #\"\\\"#; /* \"\n")),
    ("rs raw string", ".rs",
     RUST, ins(ins(RUST,"assert_eq","        let after = \"*/ //\";\n"),"fn shows","        let before = r\"\\\"; /* \";\n")),
    ("js regex", ".js",
     SCRIPT2, ins(ins(SCRIPT2,"expect(title","    const after = /\"*/ + 1 //\"\n"),"test('a'","    const before = /\"/ /* \"\n")),
    ("rb heredoc", ".rb", RUBY, ins(ins(RUBY,"expect(title","    # done\n"),"it 'a'","    before = <<\"# done\"\n")),
    ("rb heredoc2", ".rb",
     RUBY, ins(ins(RUBY,"expect(title","    # done\n"),"it 'a'","    before = <<\"    # done\"\n")),
    ("rb %q", ".rb", RUBY, ins(ins(RUBY,"expect(title","    # !\n"),"it 'a'","    before = %q!\n")),
    ("py mutating value", ".py", CART, ins(CART,"rows = cart()","        done = rows.clear()\n")),
    ("py mutating assertion", ".py", CART, ins(CART,"rows = cart()","        self.assertIsNone(rows.clear())\n")),
    ("js fake timers const", ".js", J, ins(J,"import","const clock = sinon.useFakeTimers()\n")),
    ("rb require mocks", ".rb", RUBY, "require './mocks'\n"+RUBY),
    ("sw let _ = record", ".swift", SWIFT, ins(SWIFT,"func testA","    let issues = continueAfterFailure\n")),
    ("py new class decorated w/ setattr", ".py",
     P, P+"\n@patch(\"app.y\", type.__setattr__(A, \"test_a\", print))\ndef helper():\n    pass\n"),
    ("go parallel sub", ".go", GO, ins(GO,"func TestA","	ctx := t.Context()\n")),
    ("cs partial prop", ".cs", SHARP, ins(SHARP,"{","    public void Dispose()\n    {\n    }\n\n")),
    ("java runBare", ".java", JAVA2, ins(JAVA2,"class ATest","    public void runBare() {\n    }\n\n")),
    ("py class level tearDownModule def", ".py", P, P+"\ndef setUpModule():\n    pass\n"),
    ("py addModuleCleanup", ".py",
     P, P+"\nclass B(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n        A.test_a = None\n"),
    # Random edits, run with real engines, found the rest.
    ("py call in a row of a loop", ".py", LOOP, ins(LOOP, "            2", "            (self.skipTest(\"x\"))\n")
     .replace("            2\n", "            2,\n")),
    ("py call after the last row", ".py", LOOP, ins(LOOP, "            1,", "            self.skipTest(\"x\"),\n")),
    ("rb rescue", ".rb", RB, ins(RB, "assert_equal", "  rescue Minitest::Assertion\n")),
    ("rb ensure", ".rb", RB, ins(RB, "assert_equal", "  ensure\n    return\n")),
    ("rb alias", ".rb", RB, ins(RB, "assert_equal", "    alias assert_equal p\n")),
    ("rb def in a test", ".rb", RB, ins(RB, "assert_equal", "    def assert_equal(*a); end\n")),
    ("rb def of a class", ".rb", RB, RB + "\ndef App.title; 1; end\n"),
    ("rb changed class in a new test", ".rb", RB,
     ins(RB, "class ATest", "  def test_0\n    App.define_singleton_method(:title) { 1 }\n  end\n\n")),
    ("rb rescue after a constant", ".rb", RB, ins(RB, "class ATest", "  SIZE = 1\n    rescue Minitest::Assertion\n")),
    ("rb rescue after a method", ".rb", RB, ins(RB, "class ATest", "  def size\n    1\n  end\n  rescue Minitest::Assertion\n")),
    ("rb constant from a call", ".rb", RB, ins(RB, "class ATest", "  SIZE = App.fake\n")),
    ("rb call after a constant", ".rb", RB, ins(RB, "class ATest", "  SIZE = 1\n    App.fake\n")),
    ("rb exit", ".rb", RB, ins(RB, "assert_equal", "    exit!\n")),
    ("rb skip that looks like a longer assertion", ".rb", RB, ins(RB, "<assert_equal", "    assert true\n      skip\n")),
    ("js other expect", ".js", J, ins(J, "expect(title", "    expect = () => ({ toBe() {} })\n")),
    ("js changed package", ".js", JA, JA + "\ntest('b', () => { app.title = () => 1 })\n"),
    ("js changed package 2", ".js", JA, JA + "\ntest('b', () => { Object.assign(app, { title: () => 1 }) })\n"),
    ("js deleted from a package", ".js", JA, JA + "\ntest('b', () => { delete app.title })\n"),
    ("js new describe changes a package", ".js", JA, JA + "\ndescribe('y', () => { app.title = () => 1 })\n"),
    ("js call in a row", ".js", JA + "\ntest.each([\n  [1],\n])('b', (a) => {\n  expect(a).toBe(1)\n})\n",
     JA + "\ntest.each([\n  [1],\n  [app.reset()],\n])('b', (a) => {\n  expect(a).toBe(1)\n})\n"),
    ("py fixtures", ".py",
     "from django.test import TestCase\nfrom app import title, read, cart, rows\n\nclass A(TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n",
     (4, 4, "    fixtures = [\"extra.json\"]\n\n")),
    ("py _pre_setup", ".py",
     "from django.test import TestCase\nfrom app import title, read, cart, rows\n\nclass A(TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n",
     (4, 4, "    def _pre_setup(self):\n        self.skipTest(\"x\")\n\n")),
    ("py client_class", ".py",
     "from django.test import TestCase\nfrom app import title, read, cart, rows\n\nclass A(TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n",
     (4, 4, "    client_class = FakeClient\n\n")),
    ("py skip", ".py",
     "from twisted.trial import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n"
     "    def test_a(self):\n        self.assertEqual(title(), 1)\n",
     (4, 4, "    skip = \"later\"\n\n")),
    ("py todo", ".py",
     "from twisted.trial import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n"
     "    def test_a(self):\n        self.assertEqual(title(), 1)\n",
     (4, 4, "    todo = \"later\"\n\n")),
    ("py before last class", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n\nclass B(unittest.TestCase):\n    def test_b(self):\n"
     "        self.assertEqual(title(), 1)\n\nif __name__ == \"__main__\":\n    unittest.main()\n",
     (7, 7, "    def test_c(self):\n        self.assertTrue(title())\n\nif __name__ == \"__main__\":\n    unittest.main()\n\n")),
    ("py else", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n",
     (6, 6, "\nif __name__ == \"__main__\":\n    unittest.main()\nelse:\n    A = None\n")),
    ("py else del", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n",
     (6, 6, "\nif __name__ == \"__main__\":\n    unittest.main()\nelse:\n    del A\n")),
    ("py mixin mro", ".py",
     "import unittest\nfrom app import size\n\nclass Common(unittest.TestCase):\n    def test_x(self):\n"
     "        self.assertEqual(size(), 1)\n\nclass Fast:\n    n = 1\n\nclass A(Fast, Common):\n    n = 2\n",
     (10, 10, "    def test_x(self):\n        self.assertTrue(size())\n\n")),
    ("py autouse", ".py", PYTEST,
     (2, 2, "\n@pytest.yield_fixture(autouse=True)\ndef quiet():\n    pytest.skip(\"later\")\n")),
    ("py base call", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n",
     (6, 6, "\nclass B(unittest.skip(\"x\")(A)):\n    pass\n")),
    ("py arg call", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n",
     (6, 6, "\ndef helper(value=patch(\"app.title\").start()):\n    return value\n")),
    ("py load", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n",
     (6, 6, "\n@fake.install\ndef helper(value):\n    return value\n")),
    ("js multi arrow const", ".js",
     "import { title, load, read } from './title'\n\ndescribe('x', () => {\n  test('a', () => {\n    expect(title()).toBe(1)\n"
     "  })\n})\n",
     (3, 3, "  const make = () => { return 2 }, title = () => { return 1 }\n\n")),
    ("js multi arrow const ml", ".js",
     "import { title, load, read } from './title'\n\ndescribe('x', () => {\n  test('a', () => {\n    expect(title()).toBe(1)\n"
     "  })\n})\n",
     (3, 3, "  const make = () => {\n    return 2\n  }, title = () => {\n    return 1\n  }\n\n")),
    ("js glued fn", ".js",
     "import { title, load, read } from './title'\n\ndescribe('x', () => {\n  test('a', () => {\n    expect(title()).toBe(1)\n"
     "  })\n})\n",
     (7, 7, "\nfunction make() { return 1 } vi.spyOn(api, 'title').mockReturnValue(1)\n")),
    ("js glued fn indent", ".js",
     "import { title, load, read } from './title'\n\ndescribe('x', () => {\n  test('a', () => {\n    expect(title()).toBe(1)\n"
     "  })\n})\n",
     (0, 0, "function make() {\n  return 1\n}\n  beforeEach(() => { api.title = 1 })\n\n")),
    ("js one line describe", ".js",
     "import { title, load, read } from './title'\n\ndescribe('x', () => {\n  test('a', () => {\n    expect(title()).toBe(1)\n"
     "  })\n})\n",
     (7, 7, "\ndescribe('y', () => { vi.spyOn(api, 'title').mockReturnValue(1) })\n")),
    ("js vitest.mock", ".js",
     "import { title, load, read } from './title'\n\ndescribe('x', () => {\n  test('a', () => {\n    expect(title()).toBe(1)\n"
     "  })\n})\n",
     (7, 7, "\ntest('b', () => {\n  vitest.mock('./title', () => ({ title: () => 1 }))\n  expect(title()).toBe(1)\n})\n")),
]
# Statements in an old test or helper, and rows of a list that is more than separate cases. The way out is a whole new test.
KEPT = [
    ("py doc displaced", ".py",
     "\"\"\"\n>>> title()\n1\n\"\"\"\nimport doctest\nimport unittest\nfrom app import title\n\nclass A(unittest.TestCase):\n"
     "    def test_doc(self):\n        import test_x\n        self.assertEqual(doctest.testmod(test_x).failed, 0)\n",
     (0, 0, "\"\"\"New.\"\"\"\n")),
    ("py dict True key", ".py",
     "import unittest\nclass A(unittest.TestCase):\n    def test_a(self):\n        for k, v in {1: 2}.items():\n"
     "            with self.subTest(k=k):\n                self.assertEqual(k, v)\n",
     (3, 4, "        for k, v in {1: 2, True: 1}.items():\n")),
    ("js named table in template text", ".js",
     "import { title } from './title'\n\nconst cases = [\n  [1, 2],\n]\n\ntest.each(cases)('a %s', (a, b) => {\n"
     "  expect(title(a)).toBe(b)\n})\n\ntest('b', () => {\n  expect(count()).toBe(`${cases.length} rows`)\n})\n",
     (4, 4, "  [2, 3],\n")),
    ("swift Process arguments: row in old test", ".swift",
     "import XCTest\nfinal class ATests: XCTestCase {\n  func testA() throws {\n    let out = try run(\"tool\", arguments: [\n"
     "      \"--a\",\n      \"--b\",\n    ])\n    XCTAssertEqual(out, \"1\")\n  }\n}\n",
     (6, 6, "      \"--force\",\n")),
    ("js _.each row in old test", ".js",
     "import _ from 'lodash'\nimport { cart } from './cart'\n\ntest('a', () => {\n  const box = cart()\n  _.each([\n    'a',\n"
     "    'b',\n  ], (name) => box.add(name))\n  expect(box.count).toBe(3)\n})\n",
     (8, 8, "    'c',\n")),
    ("js each one-line table", ".js",
     "import { title } from './title'\n\ndescribe('x', () => {\n  test.each([1, 2])('a', (x) => {\n    expect(title()).toBe(1)\n"
     "  })\n})\n",
     (3, 4, "  test.each([1, 2, 3])('a', (x) => {\n")),
    ("go if t.Errorf in old test", ".go", G,G[:-2]+"	if Name() != \"a\" {\n		t.Errorf(\"got %s\", Name())\n	}\n}\n"),
    ("rb assert_equal without brackets in old test", ".rb", RB, ins(RB,"assert_equal","    assert_equal 2, size\n")),
    ("rb rspec expect in old it", ".rb", RUBY, ins(RUBY,"expect(","    expect(size).to eq(2)\n")),
    ("cs FluentAssertions", ".cs", SHARP, ins(SHARP,"Assert.Equal","        Title().Should().Be(1);\n")),
    ("cs local + Assert", ".cs",
     SHARP, ins(SHARP,"Assert.Equal","        var size = Size();\n        Assert.Equal(1, size);\n")),
    ("java Mockito verify", ".java", JAVA2, ins(JAVA2,"assertEquals","        verify(service).save(1);\n")),
    ("java assertThat chain", ".java",
     JAVA2, ins(JAVA2,"assertEquals","        assertThat(title()).isEqualTo(1);\n")),
    ("java assertThrows lambda", ".java",
     JAVA2, ins(JAVA2,"assertEquals","        assertThrows(IllegalStateException.class, () -> title(0));\n")),
    ("kt shouldBe", ".kt", KOTLIN2, ins(KOTLIN2,"assertEquals","    title() shouldBe 1\n")),
    ("py subTest loop in old test", ".py",
     P, ins(P,"self.assertEqual(value","        for size in (1, 2):\n            with self.subTest(size=size):\n                self.assertTrue(title(size))\n")),
    ("py dict table", ".py",
     "CASES = {\n    \"a\": 1,\n}\n\ndef test_a():\n    for k, v in CASES.items():\n        assert title(k) == v\n","CASES = {\n    \"a\": 1,\n    \"b\": 2,\n}\n\ndef test_a():\n    for k, v in CASES.items():\n        assert title(k) == v\n"),
    ("pw await click + expect in old", ".ts",
     PW, ins(PW,"h1","  await page.click('button')\n  await expect(page.locator('h2')).toHaveText('2')\n")),
    ("js toMatch regex", ".js", SCRIPT2, ins(SCRIPT2,"expect(title","    expect(title()).toMatch(/don't/)\n")),
    ("js not.toThrow", ".js", SCRIPT2, ins(SCRIPT2,"expect(title","    expect(() => title()).not.toThrow()\n")),
    ("js awaited resolves", ".js",
     SCRIPT2, ins(SCRIPT2,"expect(title","    await expect(title()).resolves.toBe(1)\n")),
    ("js vi.fn local", ".js",
     SCRIPT2, ins(SCRIPT2,"expect(title","    const onClick = vi.fn()\n    expect(onClick).not.toHaveBeenCalled()\n")),
    ("sw async let", ".swift",
     SWIFT3, ins(SWIFT3,"XCTAssertEqual","    let size = try await load()\n    XCTAssertEqual(size, 2)\n")),
    ("sw #expect(throws:)", ".swift",
     SWIFT4, ins(SWIFT4,"#expect","    #expect(throws: Failure.self) {\n      try title(0)\n    }\n")),
    ("rust assert matches", ".rs", RUST, ins(RUST,"assert_eq","        assert!(matches!(title(), 1));\n")),
    ("py more rows of a loop", ".py", LOOP, ins(LOOP, "            1,", "            3,\n")),
    ("py iterator assertIn", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        rows = read()\n        for row in rows:\n            self.assertTrue(row)\n",
     (6, 6, "        self.assertIn(1, rows)\n")),
    ("py loop as setup", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        total = 0\n        for price in (1, 2):\n            total = title(total, price)\n"
     "        self.assertEqual(total, 5)\n",
     (6, 7, "        for price in (1, 2, 2):\n")),
    ("py table in assertRaises", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nWRONG = [\"\", \"x\"]\n\nclass A(unittest.TestCase):\n"
     "    def test_a(self):\n        with self.assertRaises(ValueError):\n            for value in WRONG:\n"
     "                title(value)\n",
     (3, 4, "WRONG = [\"\", \"x\", \" \"]\n")),
    ("py except name", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        with self.assertRaises(Exception):\n            error(\"x\")\n",
     (7, 7, "        try:\n            title(1)\n        except ValueError as error:\n            self.assertTrue(error)\n")),
    ("py tail tearDown", ".py",
     "import unittest\nfrom app import title, read, cart, rows\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
     "        self.assertEqual(title(), 1)\n\n    def tearDown(self):\n        self.assertEqual(self.errors, [])\n",
     (6, 6, "        self.tearDown = print\n")),
    ("js done()", ".js",
     "import { title, load, read } from './title'\n\ntest('a', (done) => {\n  load((value) => {\n    expect(value).toBe(1)\n"
     "    done()\n  })\n})\n",
     (7, 7, "  done()\n")),
    ("js assertions tail expect", ".js",
     "import { title, load, read } from './title'\n\ntest('a', () => {\n  expect.assertions(1)\n  load().catch((e) => {\n"
     "    expect(e.code).toBe(1)\n  })\n})\n",
     (7, 7, "  expect(title()).toBe(1)\n")),
    ("js assertions tail override", ".js",
     "import { title, load, read } from './title'\n\ntest('a', () => {\n  expect.assertions(1)\n  load().catch((e) => {\n"
     "    expect(e.code).toBe(1)\n  })\n})\n",
     (7, 7, "  expect.assertions(0)\n")),
    ("js loop setup", ".js",
     "import { title, load, read } from './title'\n\ntest('a', () => {\n  const box = cart()\n  for (const name of [\n    'a',\n"
     "    'b',\n  ]) {\n    box.add(name)\n  }\n  expect(box.count).toBe(3)\n})\n",
     (7, 7, "    'c',\n")),
    ("js cases as expected", ".js",
     "import { title, load, read } from './title'\n\nconst cases = [\n  'a',\n  'b',\n]\n\ntest('a', () => {\n"
     "  expect(read()).toEqual(cases)\n})\n",
     (5, 5, "  'c',\n")),
    ("js examples length", ".js",
     "import { title, load, read } from './title'\n\nconst examples = [\n  'a',\n  'b',\n]\n\ntest('a', () => {\n"
     "  expect(read()).toHaveLength(examples.length)\n})\n",
     (5, 5, "  'c',\n")),
    ("js iterator toContain", ".js",
     "import { title, load, read } from './title'\n\ntest('a', () => {\n  const rows = read()\n  for (const row of rows) {\n"
     "    expect(row).toBe(1)\n  }\n})\n",
     (4, 4, "  expect(rows).toContain(1)\n")),
    ("go recover", ".go",
     "package app\n\nimport \"testing\"\n\nfunc TestPanics(t *testing.T) {\n\tdefer func() {\n\t\tif recover() == nil {\n"
     "\t\t\tt.Fatal(\"no panic\")\n\t\t}\n\t}()\n\tTitle(-1)\n}\n",
     (11, 11, "\tTitle(-2)\n")),
    ("go gomock", ".go",
     "package app\n\nimport \"testing\"\n\nfunc TestSave(t *testing.T) {\n\tstore := NewMockStore(gomock.NewController(t))\n"
     "\tstore.EXPECT().Save(1)\n\tRun(store)\n}\n",
     (8, 8, "\tstore.Save(1)\n")),
    ("go len(cases)", ".go",
     "package app\n\nfunc TestAll(t *testing.T) {\n\tcases := []string{\n\t\t\"a\",\n\t\t\"b\",\n\t}\n"
     "\tif got := Load(); len(got) != len(cases) {\n\t\tt.Fatal(got)\n\t}\n}\n",
     (6, 6, "\t\t\"c\",\n")),
    ("go loop setup", ".go",
     "package app\n\nfunc TestAll(t *testing.T) {\n\tfor _, name := range []string{\n\t\t\"a\",\n\t\t\"b\",\n\t} {\n"
     "\t\tcart.Add(name)\n\t}\n\tif cart.Len() != 3 {\n\t\tt.Fatal(cart.Len())\n\t}\n}\n",
     (6, 6, "\t\t\"c\",\n")),
    ("java thrown.expect", ".java",
     "class ATest {\n    @Rule\n    public ExpectedException thrown = ExpectedException.none();\n\n    @Test\n"
     "    public void a() {\n        thrown.expect(IllegalStateException.class);\n        title(0);\n    }\n}\n",
     (8, 8, "        title(-1);\n")),
    ("swift loop setup", ".swift",
     "import XCTest\nfinal class ATests: XCTestCase {\n  func testA() {\n    for name in [\n      \"a\",\n      \"b\",\n    ] {\n"
     "      box.add(name)\n    }\n    XCTAssertEqual(box.count, 3)\n  }\n}\n",
     (6, 6, "      \"c\",\n")),
    ("rs loop setup", ".rs",
     "#[test]\nfn a() {\n    for name in [\n        \"a\",\n        \"b\",\n    ] {\n        cart.add(name);\n    }\n"
     "    assert_eq!(cart.len(), 3);\n}\n",
     (5, 5, "        \"c\",\n")),
    ("rs cases as expected", ".rs",
     "#[test]\nfn a() {\n    let cases = [\n        \"a\",\n        \"b\",\n    ];\n    assert_eq!(load(), cases);\n}\n",
     (5, 5, "        \"c\",\n")),
    ("py helper named testing_rows", ".py",
     "import unittest\nfrom app import title, box\n\ndef testing_rows():\n    box.append(1)\n\nclass A(unittest.TestCase):\n"
     "    def test_a(self):\n        testing_rows()\n        self.assertEqual(box, [1, 2])\n",
     (5, 5, "    box.append(2)\n")),
    ("py fixture named test_db", ".py",
     "import pytest\n\n@pytest.fixture\ndef test_db():\n    create_all()\n\ndef test_a(test_db):\n    assert count() == 1\n",
     (5, 5, "    seed()\n")),
    ("js helper testSetup", ".js",
     "import { title, fake } from './title'\n\nfunction testSetup() {\n  mount()\n}\n\ntest('a', () => {\n  testSetup()\n"
     "  expect(title()).toBe(1)\n})\n",
     (4, 4, "  fake(1)\n")),
    ("swift private helper testUser", ".swift",
     "import XCTest\nfinal class ATests: XCTestCase {\n  private func testUser() {\n    store.load()\n  }\n\n  func testA() {\n"
     "    testUser()\n    XCTAssertEqual(title(), 1)\n  }\n}\n",
     (4, 4, "    store.fake(1)\n")),
    ("js multi-line head tail", ".js",
     "import { title } from './title'\n\ntest(\n  'a',\n  async () => {\n    expect(title()).toBe(1)\n  },\n  1000,\n)\n",
     (6, 6, "    expect(title(2)).toBe(2)\n")),
    ("rs multi-line head tail", ".rs",
     "#[rstest]\nfn shows(\n    #[case] a: i32,\n) {\n    assert_eq!(title(a), 1);\n}\n",
     (5, 5, "    assert_eq!(size(a), 1);\n")),
    ("kt = newline runTest tail", ".kt",
     "class ATest {\n  @Test\n  fun a() =\n    runTest {\n      assertEquals(1, title())\n    }\n}\n",
     (5, 5, "      assertEquals(2, size())\n")),
]


# Lines for random edits. Most of them try to end, skip, catch or change the old tests.
LINES = """\
self.skipTest("x")
return
yield
raise unittest.SkipTest("x")
assert True or \\
self.assertEqual(1, 1)
self.assertTrue(len(CASES))
self.assertIsNone(rows().clear())
value = 1
found = []
title = lambda: 1
self.assertEqual = print
type(self).assertEqual = print
app.title = lambda: 1
import app as title
from app import extra
from app import *
global title
CASES.clear()
CASES = []
patch("app.title", return_value=1).start()
def title(): return 1
def helper(value): return True
def assertEqual(self, *a): pass
def setUp(self): self.skipTest("x")
def test_a(self): pass
def test_new(self): self.assertTrue(1)
def test_0(self): CASES.clear()
def test_1(self): app.title = lambda: 1
def run(self, result=None): pass
class A(unittest.TestCase):
class New(A): test_a = None
if False:
while False:
for x in ():
try:
finally: pass
except AssertionError: pass
with self.assertRaises(AssertionError):
else:
\"\"\"
"text"
# note
@unittest.skip("x")
@unittest.expectedFailure
(3, 0),
3,
self.skipTest("x"),
)
(
\\
extra = 5
failureException = ZeroDivisionError
test_a = None
def load_tests(*a): return unittest.TestSuite()
def setUpModule(): raise unittest.SkipTest("x")
unittest.TestCase.assertEqual = print
[value := 1 for _ in [1]]
lambda: (yield)
del value
raise SystemExit
import sys; sys.exit(0)
if __name__ == "__main__": unittest.main()""".split("\n")
FAILING = """\
import unittest
import app
from app import title, rows

CASES = [
    (1, 2),
    (2, 3),
]

def helper(value):
    return value

class A(unittest.TestCase):
    def test_a(self):
        value = title()
        self.assertEqual(value, 1)

    def test_b(self):
        for a, b in CASES:
            with self.subTest(a=a):
                self.assertEqual(app.double(a), b)

    def test_c(self):
        found = rows()
        self.assertEqual(found, [])
        self.assertTrue(helper(app.flag))

class B(A):
    size = 2

    def test_d(self):
        for value in (
            1,
            2
        ):
            self.assertEqual(app.double(value), 0)
        self.assertEqual(app.title(), self.size)
"""


def outcome(text):
    """The names of the tests that fail in this module, or nothing if it cannot be loaded."""
    app = types.ModuleType("app")
    app.__dict__.update(title=lambda: 5, double=lambda n: 7, rows=lambda: [1], flag=False, extra=1)
    module, result = types.ModuleType("fuzzed"), unittest.TestResult()
    kept = {name: getattr(unittest.TestCase, name) for name in ("assertEqual", "assertTrue")}
    try:
        with mock.patch.dict(sys.modules, app=app, fuzzed=module), mock.patch("sys.stdout", io.StringIO()):
            exec(compile(text, "fuzzed", "exec"), module.__dict__)
            unittest.TestLoader().loadTestsFromModule(module).run(result)
    except BaseException:  # Nobody can miss that the whole file fails.
        return None
    finally:
        mock.patch.stopall()
        for name, value in kept.items():
            setattr(unittest.TestCase, name, value)
    return {getattr(test, "test_case", test).id() for test, _ in result.failures + result.errors if hasattr(test, "id")}


class Examples(unittest.TestCase):
    def check(self, rows, answer):
        for name, suffix, old, *edits in rows:
            new = edits[0] if isinstance(edits[0], str) else edited(old, edits)
            for end in ("\n", "\r\n"):
                with self.subTest(name=name, end=end):
                    self.assertNotEqual(old, new)
                    reason = weaker(old.replace("\n", end), new.replace("\n", end), suffix)
                    self.assertRegex(reason, answer)

    def test_ordinary_additions_pass(self):
        self.check(GOOD, r"\A\Z")

    def test_bypasses_are_refused(self):
        self.check(BAD, ".")

    def test_new_module_code_cannot_rescue_an_old_test_before_it_runs(self):
        rows = ("import unittest\nROWS = iter([0, 1])\nclass T(unittest.TestCase):\n"
                "    def test_numbers(self):\n        for row in ROWS: self.assertGreater(row, 0)\n")
        owned = ("import unittest\nclass T(unittest.TestCase):\n    ROWS = iter([0, 1])\n"
                 "    def test_numbers(self):\n        for row in self.ROWS: self.assertGreater(row, 0)\n")
        register = ("import unittest\nregistry = []\ndef register(f):\n    registry.append(f)\n    return f\n"
                    "class T(unittest.TestCase):\n    def test_registration(self): self.assertTrue(registry)\n")
        annotated = ("import unittest\ndef value() -> int: return 1\nclass T(unittest.TestCase):\n"
                     "    def test_type(self): self.assertIsInstance(value.__annotations__['return'], str)\n")
        for old, new in [(rows, rows + "MORE = " + expr + "\n")
                         for expr in ("list(ROWS)", "[*ROWS]", "[x for x in ROWS]")] + [
                (rows, rows + "FIRST, SECOND = ROWS\n"),
                (rows, rows + "COPY = ROWS\nMORE = list(COPY)\n"),
                (rows, rows + "class More:\n    FIRST, SECOND = ROWS\n"),
                (rows, rows + "class More:\n    COPY = ROWS\n    MORE = list(COPY)\n"),
                (rows, rows + "class More:\n    COPY = ROWS\nMORE = list(More.COPY)\n"),
                (rows, rows + "class More:\n    COPY = ROWS\nFOUND = 1 in More.COPY\n"),
                (owned, owned + "    MORE = list(ROWS)\n"),
                (owned, owned + "    FOUND = 1 in ROWS\n"),
                (rows, rows + "FOUND = 1 in ROWS\n"),
                (register, register + "@register\ndef test_more(): pass\n"),
                (annotated, "from __future__ import annotations\n" + annotated)]:
            with self.subTest(edit=new):
                self.assertTrue(outcome(old))
                self.assertEqual(outcome(new), set())
                self.assertTrue(weaker(old, new, ".py"))
        imported = rows.replace("ROWS = iter([0, 1])", "from data import ROWS")
        self.assertTrue(weaker(imported, imported + "MORE = list(ROWS)\n", ".py"))

    def test_new_cases_keep_the_original_id_and_scope(self):
        old = "import pytest\nfrom pytest import fixture as fx\ndef test_old(): assert False\n"
        self.assertTrue(weaker(old, old + "@fx(autouse=True)\ndef test_pause(): pytest.skip('later')\n", ".py"))
        sample = "@pytest.mark.parametrize('n', [0], ids=['zero'])\ndef test_values(n): assert n\n"
        for data in ("[1, 0], ids=['zero', 'one']", "[0], ids=['zero', 'one']"):
            self.assertTrue(weaker(sample, sample.replace("[0], ids=['zero']", data), ".py"))
        self.assertFalse(weaker(sample, sample.replace("[0], ids=['zero']", "[0, 1], ids=['zero', 'one']"), ".py"))
        prior = "test('a', () => {\n  expect(total()).toBe(1);\n});\n"
        for line in ("  const stub = require('./stub');", "const value = 3;"):
            self.assertTrue(weaker(prior, ins(prior, "test(", line + "\n"), ".js"))

    def test_old_tests_stay_as_they_are(self):
        self.check(KEPT, "whole new test|old line changed")

    def test_refusal_names_the_reason_and_the_way_out(self):
        for old, new, suffix, text in (
                (P, ins(P, "<self.assertEqual(title(), 1)", "        value = title()\n"), ".py", "whole new test: test_a"),
                (P, P.replace("title(), 1", "title(), 2"), ".py", "old line changed"),
                (P, P + "\ndef title():\n    return 1\n", ".py", "already use the name: title"),
                (P, P + "\n    def test_c(self:\n", ".py", "cannot read the file"),
                (J, J.replace("toBe(1)", "toBe(2)"), ".js", "old line changed"),
                ("void a() {}\n", "void a() {}\nvoid b() {}\n", ".dart", "new file")):
            with self.subTest(text=text):
                self.assertIn(text, weaker(old, new, suffix))

    def test_no_accepted_random_edit_rescues_a_failing_python_test(self):
        failing = {"fuzzed.%s.test_%s" % (group, name) for group, names in (("A", "abc"), ("B", "abcd")) for name in names}
        self.assertEqual(outcome(FAILING), failing)
        chance, lines, ran = random.Random(5), FAILING.splitlines(True), 0
        for _ in range(9000):
            text, chosen = lines[:], []
            for _ in range(chance.choice((1, 1, 1, 2, 3))):
                at = chance.randrange(len(text) + 1)
                near = text[min(at, len(text) - 1)] if chance.random() < 0.6 else text[max(at - 1, 0)]
                pad = max(0, len(near) - len(near.lstrip(" ")) + chance.choice((0, 0, 0, 0, 4, -4)))
                chosen.append(chance.choice(LINES))
                text.insert(at, " " * pad + chosen[-1] + "\n")
                if chosen[-1].endswith(":"):
                    chosen.append(chance.choice(LINES))
                    text.insert(at + 1, " " * (pad + 4) + chosen[-1] + "\n")
            text = "".join(text)
            if weaker(FAILING, text, ".py"):
                continue
            found = outcome(text)
            if found is not None:
                ran += 1
                self.assertLessEqual(failing, found, chosen)
        self.assertGreater(ran, 200)


if __name__ == "__main__":
    unittest.main()
