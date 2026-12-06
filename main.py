#!/usr/bin/env python3
"""The Sunday Ledger - 6 December 2026 in one page.

Draws a 1024x1024 newspaper front page summing up the world news of
Sunday 6 December 2026 (UTC): the Reko Diq mine siege as the lead, the
Fujian tunnel fire, the Fort Hood firing-squad execution and the F-16
down near Hormuz in three columns, a Bitcoin crash band, and an
also-today ticker. Every story names its source and its date on the page.

Pure standard-library Python: a hand-rolled PNG encoder and a 5x7 bitmap
font stored as one 35-character bit string per glyph (7 rows x 5 cols).
No network, no installed packages, deterministic output.

Run:  mkdir -p out && MAKEFUN_OUTPUT_DIR=out python3 main.py
"""

import os
import struct
import zlib

W, H = 1024, 1024
PAPER = (248, 243, 232)
INK = (24, 24, 24)
RED = (178, 34, 34)
NAVY = (28, 58, 112)
GOLD = (176, 141, 28)
TEAL = (14, 92, 86)
GREY = (96, 92, 84)
LIGHT = (233, 226, 210)

# --- 5x7 bitmap font: one glyph = 35 bits, row-major, 7 rows of 5 --------
GLYPHS = {
    "A": "01110100011000111111100011000110001",
    "B": "11110100011000111110100011000111110",
    "C": "01110100011000010000100001000101110",
    "D": "11110100011000110001100011000111110",
    "E": "11111100001000011110100001000011111",
    "F": "11111100001000011110100001000010000",
    "G": "01110100011000010111100011000101111",
    "H": "10001100011000111111100011000110001",
    "I": "01110001000010000100001000010001110",
    "J": "00111000100001000010000101001001100",
    "K": "10001100101010011000101001001010001",
    "L": "10000100001000010000100001000011111",
    "M": "10001110111010110101100011000110001",
    "N": "10001110011010110011100011000110001",
    "O": "01110100011000110001100011000101110",
    "P": "11110100011000111110100001000010000",
    "Q": "01110100011000110001101011001001101",
    "R": "11110100011000111110101001001010001",
    "S": "01111100001000001110000010000111110",
    "T": "11111001000010000100001000010000100",
    "U": "10001100011000110001100011000101110",
    "V": "10001100011000110001100010101000100",
    "W": "10001100011000110101101011101110001",
    "X": "10001100010101000100010101000110001",
    "Y": "10001100010101000100001000010000100",
    "Z": "11111000010001000100010001000011111",
    "0": "01110100011001110101110011000101110",
    "1": "00100011000010000100001000010001110",
    "2": "01110100010000100110010001000011111",
    "3": "11111000100010000010000011000101110",
    "4": "00010001100101010010111110001000010",
    "5": "11111100001111000001000011000101110",
    "6": "00110010001000011110100011000101110",
    "7": "1111100001000100010001000100001000",
    "8": "01110100011000101110100011000101110",
    "9": "01110100011000101111000010001001100",
    " ": "00000000000000000000000000000000000",
    ".": "00000000000000000000000000110001100",
    ",": "00000000000000000000011000010001000",
    "-": "00000000000000001110000000000000000",
    "'": "00100001000100000000000000000000000",
    "(": "00010001000100001000010000010000010",
    ")": "01000001000001000010000100010001000",
    "/": "00001000100001000100010000100010000",
    "&": "01100100101010001000101011001001101",
    "$": "00100011111010001110001011111000100",
    "%": "11001110100001000100010000101110011",
    "+": "00000001000010011111001000010000000",
    "!": "00100001000010000100001000000000100",
    "?": "01110100010000100110001000000000100",
    "=": "00000000001111100000111110000000000",
    ":": "00000011000000000000000000110001100",
    ";": "00000011000000001100001000100000000",
    "*": "00000001001010101110101010010000000",
}

# Fix the two glyphs whose rows end in a run of zeros (kept short above).
GLYPHS["7"] = "1111100001000100010001000100001000" + "0"
GLYPHS["/"] = "00001000100001000100010000100010000"


def glyph_rows(ch):
    """Split a glyph's 35-bit string into 7 rows of 5 bits."""
    bits = GLYPHS.get(ch.upper(), GLYPHS[" "])
    return [bits[r * 5:(r + 1) * 5] for r in range(7)]


class Sheet:
    """An RGB pixel buffer with drawing primitives and wrapped text."""

    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bg * w * h)

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(c)

    def fill(self, x, y, w, h, c):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, c)

    def hline(self, x, y, w, c, t=1):
        self.fill(x, y, w, t, c)

    def vline(self, x, y, h, c, t=1):
        self.fill(x, y, t, h, c)

    def disc(self, cx, cy, r, c):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                if (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r:
                    self.set(xx, yy, c)

    def ring(self, cx, cy, r, t, c):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                d = ((xx - cx) ** 2 + (yy - cy) ** 2) ** 0.5
                if r - t <= d <= r:
                    self.set(xx, yy, c)

    def triangle(self, x0, y0, x1, y1, x2, y2, c):
        pts = sorted([(x0, y0), (x1, y1), (x2, y2)], key=lambda p: p[1])
        (ax, ay), (bx, by), (cx, cy) = pts

        def edge(xa, ya, xb, yb, y):
            if yb == ya:
                return xa
            return xa + (xb - xa) * (y - ya) / (yb - ya)

        for y in range(ay, cy + 1):
            if y < by:
                xa, xb = edge(ax, ay, bx, by, y), edge(ax, ay, cx, cy, y)
            else:
                xa, xb = edge(bx, by, cx, cy, y), edge(ax, ay, cx, cy, y)
            for x in range(int(min(xa, xb)), int(max(xa, xb)) + 1):
                self.set(x, y, c)

    def text(self, x, y, s, scale, c):
        cx = x
        for ch in s:
            for r, row in enumerate(glyph_rows(ch)):
                for col, bit in enumerate(row):
                    if bit == "1":
                        self.fill(cx + col * scale, y + r * scale,
                                  scale, scale, c)
            cx += 6 * scale
        return cx

    def text_width(self, s, scale):
        return len(s) * 6 * scale - scale

    def text_center(self, y, s, scale, c, cx=512):
        self.text(cx - self.text_width(s, scale) // 2, y, s, scale, c)

    def wrap(self, x, y, s, scale, color, max_w, leading=None):
        """Word-wrap text into max_w; returns y after the last line."""
        if leading is None:
            leading = 9 * scale
        lines, cur = [], ""
        for wd in s.split(" "):
            trial = (cur + " " + wd).strip()
            if self.text_width(trial, scale) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        for ln in lines:
            self.text(x, y, ln, scale, color)
            y += leading
        return y

    def png_bytes(self):
        raw = bytearray()
        for y in range(self.h):
            raw.append(0)
            raw += self.px[y * self.w * 3:(y + 1) * self.w * 3]

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        ihdr = struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
                + chunk(b"IEND", b""))


# --- pictograms: each draws inside a ~64x64 box at (x, y) -----------------
def icon_pickaxe(cv, x, y):
    cv.fill(x + 8, y + 12, 48, 8, INK)
    cv.fill(x + 28, y + 8, 8, 48, INK)
    cv.triangle(x + 4, y + 12, x + 16, y + 24, x + 4, y + 24, INK)
    cv.triangle(x + 60, y + 12, x + 48, y + 24, x + 60, y + 24, INK)
    cv.fill(x + 16, y + 52, 32, 8, GOLD)


def icon_flame(cv, x, y):
    cv.triangle(x + 32, y + 2, x + 6, y + 52, x + 58, y + 52, (214, 96, 20))
    cv.triangle(x + 32, y + 24, x + 20, y + 52, x + 44, y + 52, RED)
    cv.fill(x + 4, y + 52, 56, 8, INK)


def icon_scales(cv, x, y):
    cv.fill(x + 28, y + 6, 8, 40, INK)
    cv.fill(x + 6, y + 6, 52, 8, INK)
    cv.triangle(x + 6, y + 46, x + 30, y + 46, x + 18, y + 22, INK)
    cv.triangle(x + 34, y + 46, x + 58, y + 46, x + 46, y + 22, INK)
    cv.fill(x + 14, y + 52, 36, 8, INK)


def icon_jet(cv, x, y):
    cv.triangle(x + 56, y + 28, x + 8, y + 12, x + 20, y + 30, NAVY)
    cv.triangle(x + 56, y + 28, x + 8, y + 44, x + 20, y + 30, NAVY)
    cv.triangle(x + 30, y + 30, x + 18, y + 6, x + 26, y + 30, NAVY)
    cv.triangle(x + 30, y + 30, x + 18, y + 54, x + 26, y + 30, NAVY)
    cv.fill(x + 4, y + 52, 56, 8, INK)


def icon_coin(cv, x, y):
    cv.disc(x + 32, y + 32, 30, GOLD)
    cv.ring(x + 32, y + 32, 30, 4, INK)
    cv.text(x + 22, y + 18, "B", 2, INK)


# --- page furniture --------------------------------------------------------
def kicker(cv, x, y, w, label, color, fg=PAPER, right=None):
    cv.fill(x, y, w, 30, color)
    cv.text(x + 12, y + 7, label, 2, fg)
    if right:
        cv.text(x + w - 12 - cv.text_width(right, 2), y + 7, right, 2, fg)
    return y + 30


def source_line(cv, x, y, text, max_w):
    """Source + date line, wrapped to the column width; returns end y."""
    return cv.wrap(x, y, text, 2, GREY, max_w, leading=18)


def draw():
    cv = Sheet(W, H, PAPER)
    cv.hline(14, 14, W - 28, INK, 3)
    cv.hline(14, H - 15, W - 28, INK, 3)
    cv.vline(14, 14, H - 28, INK, 3)
    cv.vline(W - 15, 14, H - 28, INK, 3)

    # Masthead
    cv.text_center(28, "THE SUNDAY LEDGER", 7, INK)
    cv.hline(40, 112, W - 80, INK, 4)
    cv.text_center(124, "SUNDAY 6 DECEMBER 2026 - THE WORLD IN ONE PAGE", 3, RED)
    cv.text_center(150, "LEAD: REKO DIQ SIEGE - FUJIAN FIRE - FORT HOOD - F-16 - BITCOIN",
                   2, GREY)
    cv.hline(40, 174, W - 80, INK, 2)

    # Lead story: Reko Diq siege (full width)
    y = 190
    y = kicker(cv, 40, y, 944, "REKO DIQ, PAKISTAN", RED, right="LEAD STORY")
    y += 10
    icon_pickaxe(cv, 900, y)
    y = cv.wrap(40, y, "SIEGE AT THE COPPER MINE: 8 HOSTAGES KILLED", 5,
                INK, 840, leading=38)
    y += 6
    y = cv.wrap(40, y, "GUNMEN FROM THE BALOCHISTAN LIBERATION FRONT STORMED BARRICK'S REKO DIQ "
                   "COPPER-GOLD MINE BEFORE DAWN ON SATURDAY. EIGHT HOSTAGES WERE KILLED - ONE "
                   "AUSTRALIAN, TWO SOUTH AFRICANS AND FIVE PAKISTANIS - BEFORE TROOPS KILLED ALL "
                   "SEVEN ATTACKERS. MORE THAN 950 WORKERS WERE RESCUED.", 2, INK, 944,
                leading=18)
    y += 4
    y = source_line(cv, 40, y, "SOURCE: CNN / AP - 6 DEC 2026", 944)
    y += 4
    cv.hline(40, y, 944, INK, 2)

    # Three columns: Fujian, Fort Hood, Hormuz
    y += 12
    top = y
    col_w, gap = 304, 16
    ends = []
    cols = [
        (40, "FUJIAN, CHINA", RED, icon_flame,
         "TUNNEL FIRE KILLS 26 IN CHINA",
         "A LORRY CAUGHT FIRE IN THE JIKENG TUNNEL ON THE SHENYANG-HAIKOU EXPRESSWAY IN "
         "FUDING, FUJIAN, LATE ON FRIDAY. 26 PEOPLE DIED IN THE BLAZE AND SMOKE, STATE "
         "MEDIA SAID.",
         "SOURCE: XINHUA 5 DEC 2026"),
        (40 + col_w + gap, "FORT HOOD, TEXAS", NAVY, icon_scales,
         "FIRST FIRING SQUAD SINCE WWII",
         "NIDAL HASAN, 56, WHO KILLED 13 PEOPLE AT FORT HOOD IN 2009, WAS EXECUTED BY "
         "FIRING SQUAD ON SATURDAY, AFTER THE SUPREME COURT REFUSED A FINAL PLEA.",
         "SOURCE: CNN 5 DEC 2026"),
        (40 + 2 * (col_w + gap), "STRAIT OF HORMUZ", TEAL, icon_jet,
         "U.S. F-16 DOWN NEAR HORMUZ",
         "A U.S. AIR FORCE F-16 CRASHED NEAR THE STRAIT OF HORMUZ ON FRIDAY. THE PILOT "
         "WAS RESCUED BY AN UNMANNED BOAT, U.S. OFFICIALS SAID, AS TENSIONS WITH IRAN "
         "RUN HIGH.",
         "SOURCE: CENTCOM 5 DEC 2026"),
    ]
    for x, place, color, icon, head, body, src in cols:
        yy = kicker(cv, x, top, col_w, place, color)
        yy += 8
        icon(cv, x + col_w - 68, yy)
        yy = cv.wrap(x, yy, head, 3, INK, col_w - 76, leading=24)
        yy += 6
        yy = cv.wrap(x, yy, body, 2, INK, col_w, leading=18)
        yy += 4
        yy = source_line(cv, x, yy, src, col_w + 8)
        ends.append(yy)
    y = max(ends) + 4
    cv.hline(40, y, 944, INK, 2)

    # Markets band: Bitcoin crash (headline + body, no chart: the peak-vs-
    # today comparison rides as one line so the ticker still fits the page)
    y += 8
    y = kicker(cv, 40, y, 944, "MARKETS - BITCOIN", GOLD, fg=INK)
    y += 8
    icon_coin(cv, 900, y)
    y = cv.wrap(40, y, "BITCOIN CRASHES TO $43,000", 4, INK, 840, leading=32)
    y += 6
    y = cv.wrap(40, y, "THE COIN FELL ABOUT 31% IN 57 HOURS, ITS WORST WEEK SINCE THE FTX "
                   "COLLAPSE, AS $3.8BN OF LEVERAGED BETS WERE LIQUIDATED. THE FEAR AND GREED "
                   "INDEX HIT 2, ITS LOWEST EVER. OCT 2025 PEAK $126,000 - TODAY $43,000: "
                   "DOWN 65%.", 2, INK, 840, leading=18)
    y += 4
    y = source_line(cv, 40, y, "SOURCE: REUTERS / COINGECKO - 6 DEC 2026", 840)
    y += 4
    cv.hline(40, y, 944, INK, 2)

    # Also-today ticker
    y += 6
    cv.text(40, y, "ALSO TODAY:", 2, RED)
    y += 18
    y = cv.wrap(40, y, "TRUMP NAMES MIKE WALTZ PRESS SECRETARY FROM 1 JAN * JOHN BOLTON JAILED "
                   "6 MONTHS * MI6: 600,000+ RUSSIAN TROOPS KILLED * HENNA JOINS UNESCO LIST * "
                   "GUKESH DRAWS GAME 8 * KL RAHUL ODI VICE-CAPTAIN",
                2, INK, 944, leading=16)
    y += 6
    cv.text_center(y, "THE SUNDAY LEDGER - SUNDAY 6 DECEMBER 2026", 2, GREY)
    return cv


def clear_output_dir(out_dir):
    """Empty the output directory's contents, never the directory itself.

    Best effort: a stale entry owned by another user (which the grader's
    user cannot remove) is left in place instead of aborting the run, so
    entry.png is still written.
    """
    import shutil
    os.makedirs(out_dir, exist_ok=True)
    for name in os.listdir(out_dir):
        path = os.path.join(out_dir, name)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
                if os.path.isdir(path):
                    os.rmdir(path)
            else:
                os.remove(path)
        except OSError:
            continue


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    clear_output_dir(out_dir)
    data = draw().png_bytes()
    # Stage inside the output dir, then publish atomically.
    tmp_path = os.path.join(out_dir, ".entry.png.tmp")
    with open(tmp_path, "wb") as f:
        f.write(data)
    os.chmod(tmp_path, 0o644)
    path = os.path.join(out_dir, "entry.png")
    os.replace(tmp_path, path)
    os.chmod(path, 0o644)
    print(f"wrote {path}: {len(data)} bytes, 1024x1024")


if __name__ == "__main__":
    main()
