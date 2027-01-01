import argparse
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))

import presence

URL = "https://example.org/guide/"
HEAD = """<html lang="uk"><head><title>Тест</title>
<meta name="description" content="PRIVATE">
<link rel="alternate canonical" href="/guide/">"""
ANSWER = "<h1>Де?</h1><p><strong>Тут.</strong></p>"
BODY = "</head><body>" + ANSWER + '<a href="../more/">Далі</a></body></html>'
PAGE = HEAD + BODY


class Presence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.parser = argparse.ArgumentParser()
        presence.register(self.parser.add_subparsers())

    def run_check(self, html=PAGE, url=URL, robots=None, sitemap=None):
        files = {"index.html": html, "robots.txt": robots, "map.xml": sitemap}
        args = ["presence", "--url", url, "--html", "index.html"]
        for flag, name in (("--robots", "robots.txt"), ("--sitemap", "map.xml")):
            if files[name] is not None:
                args += [flag, name]
        for name, data in files.items():
            if data is not None:
                (self.root / name).write_bytes(data if isinstance(data, bytes) else data.encode())
        before = {p: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        with (
            patch("socket.getaddrinfo", side_effect=AssertionError),
            patch("socket.socket", side_effect=AssertionError),
            patch("subprocess.Popen", side_effect=AssertionError),
        ):
            result = presence.command(self.root, self.parser.parse_args(args))
        self.assertEqual(set(before), set(self.root.iterdir()))
        self.assertTrue(all(p.read_bytes() == data for p, data in before.items()))
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertNotIn("example.org", json.dumps(result))
        return result

    def test_optional_files_and_no_implicit_requests(self):
        result = self.run_check(HEAD + '<script src="https://example.org/PRIVATE"></script>' + BODY)
        self.assertFalse(result["attention"])
        self.assertIsNone(result["robots"])
        self.assertIsNone(result["sitemap"])
        self.assertEqual(result["json_ld"]["blocks"], 0)
        robots = "User-agent: *\nDisallow: # none\nSitemap: https://example.org/PRIVATE"
        sitemap = (
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            "<url><loc>https://EXAMPLE.org:443/guide/</loc></url></urlset>"
        )
        result = self.run_check(robots=robots, sitemap=sitemap)
        self.assertFalse(result["attention"])
        self.assertEqual(result["sitemap"], "listed")
        self.assertTrue(result["robots"]["sitemap"])
        self.assertTrue(self.run_check(sitemap=sitemap.replace("guide", "other"))["attention"])
        self.assertEqual(self.run_check(sitemap="<sitemapindex/>")["sitemap"], "index_only")

    def test_cli_before_init(self):
        html = self.root / "index.html"
        for code, data in ((0, PAGE), (1, HEAD + "</head></html>"), (2, "")):
            html.write_text(data, encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    str(BASE / "scripts/loom.py"),
                    "--root",
                    str(self.root),
                    "presence",
                    "--url",
                    URL,
                    "--html",
                    html.name,
                ],
                capture_output=True,
                check=False,
                timeout=15,
            )
            self.assertEqual(result.returncode, code)
            self.assertEqual(list(self.root.iterdir()), [html])
            self.assertNotIn(b"PRIVATE", result.stdout + result.stderr)
            self.assertNotIn(b"Traceback", result.stderr)
            if code == 2:
                self.assertFalse(result.stdout)
            else:
                self.assertEqual(json.loads(result.stdout)["attention"], bool(code))

    def test_privacy_requires_review(self):
        for html, robots in (
            (HEAD + '<meta name="robots" content="index,NOFOLLOW">' + BODY, None),
            (HEAD + '<meta name="googlebot" content="noindex">' + BODY, None),
            (HEAD + '<meta name="robots" content="noimageindex">' + BODY, None),
            (HEAD + '<meta name="robots" content="max-snippet:0">' + BODY, None),
            (HEAD + '<meta name="googlebot-news" content="unavailable_after: 2026">' + BODY, None),
            (PAGE, "User-agent: *\nDisallow: /PRIVATE"),
        ):
            result = self.run_check(html, robots=robots)
            self.assertTrue(result["review_privacy"])
            self.assertTrue(result["attention"])

    def test_ambiguous_remote(self):
        for bad in ("///other.org/", "////other.org/"):
            self.assertFalse(
                self.run_check(PAGE.replace("../more/", bad))["checks"]["internal_link"]
            )

    def test_visibility_and_metadata(self):
        self.assertFalse(
            self.run_check(HEAD + '<meta name="robots" content="index, FOLLOW">' + BODY)[
                "review_privacy"
            ]
        )
        self.assertTrue(
            self.run_check(PAGE.replace("../more/", "/about#team"))["checks"]["internal_link"]
        )
        self.assertFalse(
            self.run_check(PAGE.replace("../more/", "/guide/#team"))["checks"]["internal_link"]
        )
        for wrapper in (
            "script",
            "style",
            "template",
            "noscript",
            "div hidden",
            'div aria-hidden="true"',
            'div style="display: none"',
        ):
            hidden = f"<{wrapper}>{ANSWER}</{wrapper.split()[0]}>"
            result = self.run_check(PAGE.replace(ANSWER, hidden))
            self.assertFalse(result["checks"]["heading"])
            self.assertFalse(result["checks"]["paragraph_after_heading"])
        for old, new, key in (
            ("Тест", "", "title"),
            ("PRIVATE", "", "description"),
            ('lang="uk"', "", "language"),
            ("../more/", "https://elsewhere.org/", "internal_link"),
            ("../more/", "#part", "internal_link"),
            ("/guide/", "/other/", "canonical"),
            ("<h1>", "<h1>Дубль</h1><h1>", "heading"),
            ("Тут.", " ", "paragraph_after_heading"),
        ):
            result = self.run_check(PAGE.replace(old, new))
            self.assertFalse(result["checks"][key])
            self.assertTrue(result["attention"])

    def test_base_and_json(self):
        valid = (
            '<script type="application/ld+json">{"@context":"https://example.org/PRIVATE"}</script>'
        )
        for invalid in ("", "NaN", '{"a":1,"a":2}', '{"a":}', "[]", "[42]"):
            script = '<script type="application/ld+json">' + invalid + "</script>"
            result = self.run_check(HEAD + valid + script + BODY)
            self.assertEqual(result["json_ld"], {"blocks": 2, "invalid": 1})
            self.assertTrue(result["attention"])
        self.assertFalse(self.run_check(HEAD + valid + BODY)["attention"])
        for base in (
            "https://elsewhere.org/",
            "file:///C:/PRIVATE",
            "https://[",
            "javascript:alert()",
        ):
            result = self.run_check(HEAD + f'<base href="{base}">' + BODY)
            self.assertFalse(result["checks"]["canonical"])
            self.assertFalse(result["checks"]["internal_link"])
        local = HEAD.replace("/guide/", "guide/") + '<base href="/">' + BODY
        self.assertFalse(self.run_check(local)["attention"])

    def test_reject_invalid_inputs(self):
        for url in (
            "file:///PRIVATE",
            URL + "?token=PRIVATE",
            "http://127.0.0.1/",
            "http://[::1]/",
            "https://PRIVATE@example.org/",
            "https://localhost/",
        ):
            with self.assertRaisesRegex(ValueError, "public"):
                self.run_check(url=url)
        for xml in (
            '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///PRIVATE">]><urlset/>',
            "<urlset>PRIVATE",
            "<other/>",
            b"\x00<urlset/>",
        ):
            with self.assertRaisesRegex(ValueError, "local"):
                self.run_check(sitemap=xml)
        for data in (b"\xff", b"a" * (presence.LIMIT + 1), "<div>" * 130):
            with self.assertRaisesRegex(ValueError, "local"):
                self.run_check(data)
        os.link(self.root / "index.html", self.root / "linked")
        args = self.parser.parse_args(["presence", "--url", URL, "--html", "linked"])
        with self.assertRaisesRegex(ValueError, "local"):
            presence.command(self.root, args)

    def test_optional_end_tags_are_not_nesting(self):
        rows = range(200)
        for part in ("<ul>" + "".join("<li><a href=/a>%d</a>" % i for i in rows) + "</ul>",
                     "<table><thead><tr><th>a<th>b<tbody>" + "".join("<tr><td>%d<td><b>x</b>" % i for i in rows) + "</table>",
                     "".join("<p>%d<h2>Part</h2>" % i for i in rows), "<dl>" + "<dt>a<dd>b" * 200 + "</dl>",
                     "<select>" + "<optgroup label=a><option>a<option>b" * 100 + "</select>",
                     "<ruby>" + "<rt>a<rp>b" * 100 + "</ruby>"):
            with self.subTest(part[:12]):
                self.assertFalse(self.run_check(PAGE.replace("</body>", part + "</body>"))["attention"])
        for part in ("<div>" * 130, "<ul><li>" * 65, "<table><tr><td>" * 43, "<dl><dd><p>" * 43):
            with self.subTest(part[:12]), self.assertRaisesRegex(ValueError, "Check local files"):
                self.run_check(PAGE.replace("</body>", part + "</body>"))

    def test_an_implied_end_never_shows_hidden_text(self):
        for hidden in ("<div hidden><p>a<p>b</div>", "<ul hidden><li><p>a<li><p>b</ul>",
                       "<table hidden><tr><td><p>a<tr><td><p>b</table>", "<ul><li hidden><div><p>a<p>b</div></ul>",
                       "<template><p>a<p>b</template>"):
            result = self.run_check(PAGE.replace("<p><strong>Тут.</strong></p>", hidden))
            self.assertFalse(result["checks"]["paragraph_after_heading"], hidden)
        for shown in ("<p hidden>a<p>b", "<ul><li hidden>a<li><p>b</ul>"):
            result = self.run_check(PAGE.replace("<p><strong>Тут.</strong></p>", shown))
            self.assertTrue(result["checks"]["paragraph_after_heading"], shown)
