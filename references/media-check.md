# Check a video export against its brief

Choose measurable requirements before export. State which rendition, video stream and audio track matter. Preserve the original. Write to a new local file and keep the exact output digest with the report. Combine with [editing](video.md) or [rendering](motion.md). Make one report per variant. Never carry measurements across edits.

## Measure the delivered copy

For your own standalone local export, use an approved media inspector in an isolated environment. With trusted FFmpeg tools already available, typical read-only checks are

~~~sh
ffprobe -v error -show_streams -show_format -of json final.mp4
ffmpeg -nostdin -hide_banner -i final.mp4 -map 0:a:0 -af ebur128=peak=true -f null -
~~~

Run the second command only for the selected audio stream, adjusting the index as needed. Keep raw metadata private. Avoid playlists and external resources. Confirm full decode, orientation, display aspect, frame timestamps and end-to-end sync. An average rate alone cannot verify constant cadence. Use null for an unverified required rate. Inspect the final loudness summary and true peak. Never assign a default loudness target to every service. Check speech, captions and playback on the intended device.

## Compare a report

Try `loomix media-check --input examples/media-check.json`. The [synthetic report](../examples/media-check.json) intentionally has no matching file. For your own report add `--file final.mp4` using an approved relative path in the same stationary root. The checker reads a JSON file up to 32 KiB and optionally hashes a local file up to 64 MiB. It never executes a decoder, edits or uploads. Larger exports require separate native verification. A refused file is reported as missing, empty, over 64 MiB or not a regular file inside the root. Any other refusal concerns the report.

- Use positive integer pixels, millisecond duration, byte length and exact positive `[numerator, denominator]` fps. Duration targets are inclusive bounds. The byte limit is inclusive. With a file, its actual length determines the limit check even when the report omits the size. A conflicting declared length is a separate file-size failure. Audio presence is a boolean.
- Use signed integer tenths of LUFS for integrated loudness and tenths of dBTP for true peak. For example, −14.0 LUFS is −140. Give a loudness interval and peak ceiling when required. Set unused targets to null, including both for silent output. A measured sound level requires confirmed audio.
- Keep all fields. Record unknown measurements as null. Supply a lowercase SHA-256 digest of the measured bytes. Re-measure after every change. If the digest or length conflicts, discard the association and verify the intended file again.

The example flags 30000/1001 versus 30 fps, an unmeasured peak and missing file evidence. Exit 1 distinguishes failed comparisons from missing measurements. Exit 2 rejects invalid input. Exit 0 means the declared comparisons and file match. Only byte length and digest are checked directly. A matching digest cannot establish that the report is accurate or the video plays. Review actual frames at cuts, motion extremes, caption boundaries and the final hold before delivery.
