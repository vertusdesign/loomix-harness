# Voice and dubbing

Use this check for a localized script or a replacement take. Work in a stationary, private project directory with approved local inputs. No account, speech engine or media download is needed. In the trusted kit, try the [fictional station announcement](../examples/voice.json).

```
python -I -B -X utf8 scripts/loomix.py voice --input examples/voice.json
```

The example checks two lines in each of two languages. Its review codes are fictional. In `plan` mode a clean report covers the declared script and caption windows only. Duration is null. Nobody has heard or approved a recording through this command.

## Prepare the lines

Copy the example into your private project. Use the trusted script with `--root PROJECT` and root-relative paths with forward slashes. Keep scripts, consent records, raw recordings, keys and reports outside Git.

- Supply one UTF-8 JSON object up to 1 MiB with `schema` 1, `mode`, 1–16 distinct `locales` and 1–64 `scenes`. Use language tags such as `en`, `fr-CA` or `zh-Hant-TW`. Keep spelling consistent in `lines`.
- Give each scene a unique `id`, integer `start_ms` and `end_ms` between 0 and 300000, and one line per locale. Order scenes by time with positive lengths and no overlap. For several cues in a shot, split the shot into consecutive windows. Scene and voice IDs start with a lowercase ASCII letter and use up to 32 lowercase letters, digits, hyphens or underscores.
- Put the approved localized line in `script` and the intended speaker alias in `voice`. In `review`, reference the exact script approval, material rights, voice rights and speaker consent using the keys in the example. Use opaque references of up to 96 ASCII letters, digits, periods, hyphens or underscores, starting with a letter or digit. Omit a pending reference to flag it. A person must verify scope, identity, validity and any limits before use. Reassess affected approvals when the text, speaker, recording or intended use changes.
- In `pronunciation`, map up to 16 terms to spoken readings or phonetic notes. Terms are literal, case-sensitive substrings up to 64 characters. Use up to 128 characters per reading, `null` for a pending reading or `{}` for no special terms. Check names, acronyms and numbers with the [locale reviewer](localization.md).
- Set `caption.start_ms` and `caption.end_ms` on the same clock. This check assumes a verbatim cue. Use plain, single-line text up to 140 characters for both `script` and `caption.text`. They are compared after Unicode NFC normalization. Review adapted captions, speaker labels and non-speech cues separately.

## Check recordings

Change `mode` to `recorded` and add a `wav` path to each line, for example `"wav": "takes/arrival-fr.wav"`. Use a local mono or stereo 16-bit PCM WAV at 8–48 kHz, at most five minutes and 64 MiB per take and 128 MiB total, counting repeated paths. Avoid links and hidden directories. Each take starts at the caption start, as in [motion mix](motion-toolkit.md). The checker measures PCM frames, including silence, rounding up to the next millisecond when needed.

A 3200 ms take starting at zero in a 2000 ms scene overruns by 1200 ms. If the next 2000 ms take starts at 2000 ms, the report also identifies the 1200 ms collision in that language. Shorten and reapprove the line or extend the shot and move affected cues. The checker never trims or rewrites a file. Listen for meaning, speaker, pronunciation and alignment in the actual export. Match clip formats before mixing.

## Repeat a review

Save a clean, reviewed JSON report privately as UTF-8. Use it as a comparison point after replacing a take.

```
loomix voice --input narration.json --baseline reviewed.json
```

Scene and locale numbers start at one in manifest order. The checker rereads all inputs and measures current audio on every run. It fingerprints the contents, including the actual WAV bytes. Focus repeat listening on `changed` lines and their `neighbor` lines in the same language. This covers both adjacent cues and more distant collisions. A shared scene boundary edit affects every language in that scene. A change to the mode, ordered scene IDs or locale list requests a `full` review. Omit the baseline for a fresh review or if its origin is uncertain. A comparison cannot authenticate an earlier review.

Exit 0 means no detected issue within the selected mode. Exit 1 signals findings, with totals and up to 64 details. Exit 2 means invalid input, an unsuitable baseline or an unreadable file. Resolve missing evidence before using a recording. The report omits script text, paths and speaker identities. Treat its fingerprints and timing as private.

## Keep authority separate

The checker runs offline and always returns `authorizes_action: false`. It cannot synthesize, transcribe, clone, enroll a voice, send material or spend money. For any external operation obtain separate explicit approval for the exact provider, recipient, operation, material, speaker consent, rights, disclosure, retention and deletion terms. Confirm the current price, units, retries, hard spending limit and stop condition before incurring any charge. Stop when any permission or cost is unclear. Never place credentials or service instructions in the manifest.

## When a speaker or intended use changes

Give each line a stable pseudonymous `voice`. You may add a local `use` identifier such as `preview` or `paid-campaign`. Change it when the audience, territory, channel or commercial purpose changes. Compare with a clean baseline. A different speaker, use or layout triggers `reconfirm_voice_rights` even when a previous consent reference is still present. A changed cue from an older report without a `rights_scope` digest gets the same conservative reminder. A new take alone still gets a listening review.

Check the person's consent and the permitted uses of source material, script and voice independently. Resolve the findings with the responsible person and create a fresh reviewed baseline. The checker cannot infer an undisclosed change of use, authenticate consent or authorize synthesis.
