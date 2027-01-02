# Localization for a specific audience

Start with the product's real catalogs and [writing guidance](writing.md). Ask who reads each message, what they can do next and what goes wrong if they misunderstand it. Preserve the actor, amount, condition, consent, uncertainty and recovery step. Keep translator notes, stable keys and whole messages together. Give distinct senses separate keys. A noun such as “Lap” and an action that records a lap may need different words.

## Choose the local wording

1. List the supported language, script, region, product surface and fallback chain for each build. Confirm the audience and level of formality for each domain. Track the app, operating system, device and content language separately. Never infer a reader's nationality, preferences or profession from a locale.
2. Gather the approved product terms, actual screen and state, local conventions and current sector terminology. Record each concept's meaning, permitted inflections, excluded senses, pronunciation where useful and the reason for any variation. A Spanish runner might prefer *celular* in Mexico and *móvil* in Spain. Confirm with the intended readers before applying either across the product.
3. Use a neutral local expression when evidence is weak. For regional speech, community slang or industry shorthand, obtain a current example from the intended community, check meaning with a fluent local reviewer and a practitioner, and record the audience, channel, date and permission. Test comprehension with a newcomer. Keep an unambiguous alternative for critical actions, warnings, accessibility text and broader audiences. Avoid stereotypes and invented idioms. Reopen the decision if the context changes.
4. Give the reviewer the source, screen, action, prior state and next state. Have them describe the result without seeing the translation brief. Check numbers, exclusions, tone and terms against that explanation. Resolve disputes with the product and language owners. Leave missing approvals open.

## Check the native build

| Surface | What to exercise |
| --- | --- |
| All targets | Compare extracted keys, format arguments, escapes and resources with the installed package. Test first launch, unsupported locale, partial fallback, switching while open and reopening. Include notifications, validation errors, offline recovery, spoken labels and store copy in scope where shipped. |
| Quantities and time | Use the runtime's locale data. Check zero, one, two, teens, category boundaries, fractions, negatives, units, currency and rounding. Exercise script-specific digits, calendars, date order, time zones, daylight changes and 12/24 hour preferences. Compare rendered values with known inputs. [Unicode plural rules](https://www.unicode.org/cldr/charts/latest/supplemental/language_plural_rules.html) |
| Layout and assistive technology | Try expansion and RTL pseudo-locales, then real translations. Capture the longest and widest renderings, smallest viewport, largest supported text and missing glyph fallback. Verify line breaks, focus, keyboard shortcuts, truncation, screen-reader language, reading order and the spoken action and value. |
| Web and desktop | Set the document language and base direction. Check mixed names, IDs, prices, phone numbers and punctuation. Isolate inserted values using native facilities, mirror directional navigation and retain the meaning of symbols and charts. Test resizing, scaling and accelerators. [W3C bidi guidance](https://www.w3.org/International/articles/inline-bidi-markup/) and [Windows localization](https://learn.microsoft.com/en-us/windows/apps/design/globalizing/prepare-your-app-for-localization) |
| Mobile | Validate the shipped [Android resources](https://developer.android.com/guide/topics/resources/string-resource) or [Apple string catalog](https://developer.apple.com/documentation/Xcode/localizing-and-varying-text-with-a-string-catalog) with the platform toolchain. Exercise plural selection, device variants and [pseudolocales](https://developer.android.com/guide/topics/resources/pseudolocales) where supported. |
| Watch faces | Follow the actual platform contract and [WFF workflow](wff.md). Trace editable sources through the package. Compare active, ambient, editor, complications and spoken values where supported. Use the smallest round display, edge and arc positions, extreme dates and wide digits. Check the face and phone independently. Test locale fallback, calendar and time zone separately. For WFF verify the ordered list in [Localization](https://developer.android.com/reference/wear-os/wff/common/localization) with matching and unmatched system locales. |

Keep redacted observations per build, locale, platform, device, state and input. Record the expected and observed results, reviewer, open issues and retest. Distinguish a screenshot from assistive technology testing, a simulator from a device, and language review from product approval.

## Optional offline comparison

Prepare a reviewed export using the [synthetic example](../examples/localization.json). Run the installed CLI against its containing project.

~~~sh
loomix --root /work/project localization --input examples/localization.json
~~~

Uppercase bracket tokens such as `[HEART_RATE]` and `[MIN_Z]` are protected. Check full expressions with the native parser. The example covers short running sessions with integer lap counts below 1,000 and no compact notation. Its Spanish forms cover that bounded use. Derive categories again for other values and runtimes. The example deliberately has empty review records and returns exit 1.

Use one stable, ordinary UTF-8 JSON file up to 1 MiB. Paths are relative to the root and use forward slashes. With `--input` only this file is read. No installation of a project binding is needed. Reconcile the export with native catalogs and the intended target list separately. A target missing from the whole file is invisible to this comparison.

- Set `version` to 1 and `build` to the exact build identifier. Give `source` and each of 1–32 `targets` a `locale`, a `cardinal` list containing `other` and a `messages` object. Use the common [BCP 47](https://www.rfc-editor.org/rfc/rfc5646) subset of a two- or three-letter language, optional four-letter script and optional two-letter or three-digit region. Validation checks shape only.
- Give each of 1–1,000 source keys a `context`, up to eight concept IDs in `terms` and `text`. Values are strings or objects with one string for each declared cardinal category. Target messages map the same keys directly to translated values. Limit each key and form to 8,192 code points. For a new target category the comparison uses the source's `other`. Inspect legitimate differences such as an omitted count in a dual form.
- Specify each target's lowercase `platform` identifier, `direction` of `ltr` or `rtl`, `domain` and `audience`. Use one entry per locale and platform. Use `wff`, `wearos`, `watchos` or `watch` for watch surfaces. Split exports if the native message contracts differ.
- Define every referenced concept in the target `glossary` with `register` of `neutral`, `brand`, `regional`, `industry` or `slang`. List up to 16 phrases each in `allowed` and `avoid` with at least one allowed. Each linked form needs an allowed phrase and no excluded phrase. Matching uses NFC and exact case. Include approved capitalizations. Keep register, matching mode and both lists consistent across platforms for the same locale, domain and audience. The default `word` check treats adjacent letters, digits, underscores and marks as part of the word. Use `"match": "literal"` for a substring, for example in unspaced text. Review false matches, morphology, spelling variants and untagged contexts manually. The same concept, locale, audience and domain should have the same register and phrase sets across platforms. A difference raises `term_conflict`. Record deliberate exceptions with the reviewer.
- Start with `review` set to `{}`. Store real evidence privately. For each reviewed target record its corresponding `revisions` value under `review.revision` and opaque reference IDs under `language`, `runtime`, `layout` and `accessibility`. Include `usage` for any non-neutral register, `bidi` for RTL or mixed RTL text, and `watch` for a watch surface. Each reference starts with an ASCII letter or digit and can contain letters, digits, dots, underscores and hyphens, up to 96 characters. Record approvals only after the review. A changed build, source or target invalidates the corresponding revision. Repeat affected checks before renewing references.

Exit 0 means the declared checks raised no findings. Exit 1 means inspect the counts and up to 32 findings. Missing messages take priority in this sample. Target and source message positions start at 1 in file order. A null position indicates a broader finding or an unmatched key. Missing references have a `review_` prefix. Exit 2 means invalid arguments, path, encoding, size or schema. Keep the output local. It contains revision hashes and positions without message text or evidence IDs.

The comparison tracks common named and indexed placeholders with repetition (`{name}`, `${id}`, `%1$@`, `%L1`), ordered unnumbered printf arguments, simple markup, line breaks, links, quantities and unsafe bidi controls. A percent sign that ends a number, as in `20%.` or `10%-20%`, is text. A changed count of blank-line breaks or Unicode paragraph separators raises `paragraph`. Check the rendered layout. An `empty` result can mean a label kept only the placeholder. Review legitimate changes such as a translated unit of measure with the language owner. The comparison cannot prove argument meaning, identify all format dialects, parse nested ICU branches, derive language rules, verify a reviewer or measure layout. Use native checks for escaping, ordinals, gender, selection, ranges and nested patterns. Review references are declarations. Never use this report alone for acceptance.

## Read native catalogs

To compare native files directly, review the paths and save a manifest such as `native.json` in the project root. Keep the build, locale, plural, audience and review fields above. Replace `messages` with `files`. List every required target even if a translation may be missing.

~~~json
{
  "version": 1,
  "build": "demo-1",
  "source": {
    "locale": "en", "cardinal": ["one", "other"],
    "files": ["en.lproj/Localizable.strings"]
  },
  "targets": [{
    "locale": "fr", "cardinal": ["one", "other"],
    "platform": "ios", "direction": "ltr",
    "domain": "Library", "audience": "Readers",
    "files": ["fr.lproj/Localizable.strings"],
    "glossary": {}, "review": {}
  }]
}
~~~

~~~sh
loomix --root /work/project localization --catalogs native.json
~~~

For a small test put `"open" = "Open %@";` and `"open" = "Ouvrir %@";` in the respective files. Expect only the four missing review references. Remove the French entry to see `missing_message`. For real use add source context and glossary links under `source.notes`, for example `{"open":{"context":"Button that opens a book","terms":[]}}`. An unannotated message uses the first 1,024 characters of its key as context and has no term checks.

- Apple tables support quoted `.strings` pairs with comments, common escapes and UTF-8 or BOM-marked UTF-16. Add `.stringsdict` files to the same lists for XML plists with one integer plural rule per key, such as `%#@count@`. Use unique keys across tables and a consistent argument type.
- For a shared Xcode catalog use `"files": ["Localizable.xcstrings"]` on the source only. Version 1.0 supports plain string units and direct plural variations. Match `sourceLanguage`. A missing source localization uses its key. Only translated target units count. Missing or unfinished translations raise `missing_message` or `plural`. Entries with `shouldTranslate` set to false are excluded, as is an entry with a blank key and no visible text in any compared language.
- For Android use paths such as `res/values/strings.xml` and `res/values-fr/strings.xml` and set the target platform accordingly. Plain `string` and `plurals` resources support XML entities and common Android escapes. Resources marked `translatable="false"` are excluded.

Use one platform family per manifest. Each list holds 1–8 distinct project-relative paths. Keep the files stationary. The command reads only the manifest and named files, with no directory scan. Use UTF-8 unless noted above. Limits are 1 MiB per file, 4 MiB for a shared Xcode catalog and 16 MiB for the native files combined. The matrix limits still apply. Reviews cover the exact source and target paths and bytes. Editing a shared catalog invalidates all its reviews.

Unsupported inputs such as binary plists, device variants, substitutions, rich XML, arrays, resource references and custom DTDs require a reviewed export. Keep the platform compiler and native checks in the workflow.
