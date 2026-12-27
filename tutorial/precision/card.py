"""Tiny RGB glyph for the offline qualification walkthrough."""


def glyph():
    ink = "#142230"
    black = bytes.fromhex(ink[1:])
    white = b"\xff" * 3
    rows = ["11111", "00100", "00100", "00100", "00100", "00100", "00100"]
    return 5, 7, b"".join(black if bit == "1" else white for row in rows for bit in row)


def title(text):
    return text.strip() or "Untitled"
