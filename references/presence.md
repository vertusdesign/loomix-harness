# Review a local snapshot of a public page

Before publication, check whether a reader can identify the topic, find a direct answer and reach related material. Use only authorized public content free of personal information, keys and access links. Determine first whether the page is intended for search. Keep private pages closed.

Prepare the HTML for one page in a separate local directory. If available, include robots.txt and an XML sitemap from the same site and period. Supply regular UTF-8 files up to 1 MiB each. Use paths relative to the root with `/` separators. Give the expected public HTTP(S) address with its exact path and no login, query or fragment. Use the ASCII form of international domain names. Elements may nest up to 128 levels. List items, paragraphs and table cells without an end tag do not count as nested.

~~~sh
loomix --root snapshot presence --html guide/index.html --url https://example.org/guide/
loomix --root snapshot presence --html guide/index.html --url https://example.org/guide/ --robots robots.txt --sitemap sitemap.xml
~~~

The command works before `init`. It opens no addresses, runs no JavaScript, fetches no JSON-LD contexts and writes no snapshot or report. Output contains only fixed fields, states and counters. The shell may save arguments in its history.

| Field | How to interpret the result |
|---|---|
| `review_privacy` | Check the purpose of restrictions first. Triggers include robots or bot-specific directives in HTML and any nonempty Disallow in the supplied robots.txt. The rule may apply to another address. Never remove it just to clear a finding. |
| `checks` | Expect a nonempty lang, one nonempty title, description and h1 each, and one canonical for the supplied address. Relative links use base. Review external, ambiguous or malformed bases. |
| `paragraph_after_heading` | A nonempty paragraph follows h1 in HTML. Read it separately to check whether it answers the reader's question, states conditions and includes verifiable facts. The check skips scripts, templates and explicitly hidden text. Check styles and actual visibility in a browser. |
| `internal_link` | An ordinary outgoing link points to another address with the same scheme, host and port. Also verify the route back to this page from site navigation. |
| `robots`, `sitemap` | Missing files return `null`. For robots.txt the check looks for entries. For XML sitemaps, `listed` means a match in url/loc and `not_listed` means no match. For `index_only` supply the relevant child sitemap separately. DTDs and custom XML entities are forbidden. |
| `json_ld` | Counts blocks and unreadable or invalid blocks. Expect an inline nonempty JSON object or an array of nonempty objects without duplicate keys. Markup is optional. Check the contents against visible text manually. |

Exit code 0 means these local signals raised no concerns. Code 1 asks for review of flagged signals against the intended behavior. For code 2 check the address, sizes, paths and file formats. After corrections repeat the check on a fresh snapshot. A snapshot cannot establish site availability, rules for a specific crawler, HTTP headers, indexing, search ranking or citations in AI answers.

Compare the opening answer with the reader's question, date and primary evidence. Check that other reachable pages link here and visible text matches the JSON-LD claims. If the project supports llms.txt, compare its addresses with canonical URLs and check that it excludes private areas. This optional file provides no access control. Recheck earlier findings on a new export after changes.

For meta names equal to robots, ending in bot or matching googlebot-news or googlebot-image, review every directive except all, index and follow. Unknown directives also trigger review. Local HTML omits HTTP headers. Internal link checks ignore fragments after `#`. A different section of the same page does not count as a separate page. Only unambiguous HTTP(S) addresses without query parameters enter the comparison.
