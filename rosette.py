"""The engraving, off the page.

A native port of the site's engine-turned rosette (site/assets/engine.js):
the same seeded two-frequency trochoids, a hairline pass and a burin-swell
pass, tone from line density — never from grey. Drawn through CoreGraphics
instead of a <canvas>, so the menu-bar medallion and the status card carry
the mark of the landing page. Ink on ivory, no image files anywhere.

Sizes here are in the plate's own units (radius 486, as on the site);
callers hand the painter a scale that maps plate units to points.
"""
import math

TAU = math.pi * 2

# the house palette — site/assets/manner.css
INK = (34 / 255, 29 / 255, 18 / 255)             # --ink, iron gall
INK_MID = (92 / 255, 83 / 255, 67 / 255)         # --ink-mid
PAPER_HIGH = (249 / 255, 245 / 255, 236 / 255)   # --paper-high, a lifted card
RULE = (203 / 255, 194 / 255, 171 / 255)         # --rule, the hairline
OXBLOOD = (112 / 255, 47 / 255, 33 / 255)        # --oxblood

# The menu-bar mark is constant across launches; card plates are fresh
# impressions, one per visit, exactly as the site prints them.
ICON_SEED = 0x536F6E69  # "Soni"


def mulberry32(seed):
    """The site's seeded PRNG, bit-for-bit, so plates match across ports."""
    a = seed & 0xFFFFFFFF

    def rnd():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * ((1 | a) & 0xFFFFFFFF)) & 0xFFFFFFFF
        t = (((t + (((t ^ (t >> 7)) * ((61 | t) & 0xFFFFFFFF)) & 0xFFFFFFFF))
              & 0xFFFFFFFF) ^ t) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0

    return rnd


class Speech:
    """A synthetic speaking voice, amplitude only — syllables, gaps, breaths."""

    def __init__(self, rnd=None):
        import random
        self.r = rnd or random.random
        self.env = 0.0
        self.t = 0.0
        self.target = 0.0
        self.until = 0.0
        self.syll = 0

    def tick(self, dt):
        self.t += dt
        if self.t >= self.until:
            self.syll += 1
            if self.syll % 9 == 0:               # breath between phrases
                self.target = 0.03
                self.until = self.t + 0.24 + 0.3 * self.r()
            elif self.target > 0.3:              # consonant gap
                self.target = 0.05 + 0.1 * self.r()
                self.until = self.t + 0.04 + 0.08 * self.r()
            else:                                # a voiced syllable
                self.target = 0.45 + 0.5 * self.r()
                self.until = self.t + 0.09 + 0.13 * self.r()
        self.env += (self.target - self.env) * min(1.0, dt * 16)
        return self.env


def compose_seal(seed):
    """The seal plate — the heart of the site's rosette, cleanly re-rimmed.
    Right at status-card size (a disc of 30–40 pt)."""
    rr = mulberry32((seed ^ 0x9E3779B9) & 0xFFFFFFFF)
    p0 = rr() * TAU
    bands = [
        {"kind": "circle", "r": 46, "a": 0.45, "w": 0.5},
        {"kind": "circle", "r": 51, "a": 0.7, "w": 0.6},
    ]
    # the heart lattice, thinned to every other cut so 30 pt stays crisp
    for k in range(0, 13, 2):
        r = 59 + k * 7
        bands.append({"r": r,
                      "waves": [(24, r * 0.062, p0 + k * 0.42),
                                (7, r * 0.05, -k * 0.26)],
                      "a1": 0.55, "a2": 0.84})
    bands.append({"kind": "circle", "r": 158, "a": 0.75, "w": 0.6})
    bands.append({"kind": "circle", "r": 171, "a": 0.8, "w": 0.7})
    bands.append({"kind": "circle", "r": 176, "a": 0.55, "w": 0.5})
    for b in bands:
        b["drift"] = (rr() - 0.5) * 0.3
    bands.sort(key=lambda b: b["r"])
    return bands, 24


def compose_icon(seed):
    """The menu-bar mark — the hero's half-risen sun, cut far coarser so the
    lathe-work still reads at menu-bar size: two calm rings, a doubled rim.
    Ring widths are set by icon_image (they scale with the mark)."""
    rr = mulberry32((seed ^ 0x9E3779B9) & 0xFFFFFFFF)
    p0 = rr() * TAU
    bands = [{"kind": "circle", "r": 34, "a": 0.9, "w": 0.7}]
    for k, r in enumerate((78, 122)):
        bands.append({"r": r,
                      "waves": [(9 + 2 * k, r * 0.045, p0 + k * 0.9),
                                (5, r * 0.022, -k * 0.6)],
                      "a1": 0.9, "a2": 0.9})
    bands.append({"kind": "circle", "r": 168, "a": 1.0, "w": 1.1})
    bands.append({"kind": "circle", "r": 179, "a": 0.6, "w": 0.7})
    for b in bands:
        b["drift"] = (rr() - 0.5) * 0.3
    bands.sort(key=lambda b: b["r"])
    return bands, 11


def paint(ctx, bands, max_n, cx, cy, scale, phase=0.0, env=0.0,
          ink=INK, alpha=1.0, hairline=None, swell_ratio=1.75, half=False):
    """Two passes per ring: the full hairline, then the burin swell — arcs
    where the cut deepens, thick-and-thin without grey. `ctx` is a CGContext;
    the caller owns the coordinate system. `half` prints only the upper half
    (y up) — the sun over its horizon, as on the hero."""
    import Quartz as Q

    lw = hairline if hairline is not None else max(0.42, 0.55 * min(1.0, scale * 2.6))
    segs = int(min(720, max(110, max_n * 9.5)))
    if half:
        segs //= 2
    swell_amp = 1 + env * 0.16            # the lathe turns faster, not fatter
    cut = 0.52 - env * 0.22               # pressure widens the burin
    a0, a1 = (0.0, math.pi) if half else (0.0, TAU)

    Q.CGContextSaveGState(ctx)
    Q.CGContextTranslateCTM(ctx, cx, cy)
    Q.CGContextSetLineJoin(ctx, Q.kCGLineJoinRound)
    Q.CGContextSetLineCap(ctx, Q.kCGLineCapRound)

    for b in bands:
        if b.get("kind") == "circle":
            Q.CGContextSetRGBStrokeColor(ctx, *ink, b["a"] * alpha)
            Q.CGContextSetLineWidth(ctx, b.get("w", 0.5))
            if half:
                Q.CGContextBeginPath(ctx)
                Q.CGContextAddArc(ctx, 0, 0, b["r"] * scale, a0, a1, 0)
                Q.CGContextStrokePath(ctx)
            else:
                Q.CGContextStrokeEllipseInRect(
                    ctx, Q.CGRectMake(-b["r"] * scale, -b["r"] * scale,
                                      2 * b["r"] * scale, 2 * b["r"] * scale))
            continue

        ph = phase * (1 + b["drift"])
        waves = b["waves"]

        # pass 1 — the hairline
        Q.CGContextSetRGBStrokeColor(ctx, *ink, b["a1"] * alpha)
        Q.CGContextSetLineWidth(ctx, lw)
        Q.CGContextBeginPath(ctx)
        for s in range(segs + 1):
            t = a0 + (s / segs) * (a1 - a0)
            r = b["r"]
            for n, A, w0 in waves:
                r += A * swell_amp * math.sin(n * t + w0 + ph)
            x = math.cos(t) * r * scale
            y = math.sin(t) * r * scale
            if s == 0:
                Q.CGContextMoveToPoint(ctx, x, y)
            else:
                Q.CGContextAddLineToPoint(ctx, x, y)
        Q.CGContextStrokePath(ctx)

        # pass 2 — the swell, on the deep side of the low-frequency wave
        n_lo, _a_lo, w_lo = waves[1]
        Q.CGContextSetRGBStrokeColor(ctx, *ink, b["a2"] * alpha)
        Q.CGContextSetLineWidth(ctx, lw * swell_ratio)
        Q.CGContextBeginPath(ctx)
        pen = False
        for s in range(segs + 1):
            t = a0 + (s / segs) * (a1 - a0)
            deep = math.sin(n_lo * t + w_lo + ph * 0.6)
            if deep > cut:
                r = b["r"]
                for n, A, w0 in waves:
                    r += A * swell_amp * math.sin(n * t + w0 + ph)
                x = math.cos(t) * r * scale
                y = math.sin(t) * r * scale
                if pen:
                    Q.CGContextAddLineToPoint(ctx, x, y)
                else:
                    Q.CGContextMoveToPoint(ctx, x, y)
                pen = True
            else:
                pen = False
        Q.CGContextStrokePath(ctx)

    Q.CGContextRestoreGState(ctx)


def icon_image(width=20.0, height=14.0):
    """The hero's half-risen sun as a menu-bar template image: black ink on
    clear, so macOS prints it correctly on light and dark bars alike. The
    horizon runs the full width; the sun fits inside it, rim and all."""
    import Quartz as Q
    from AppKit import NSGraphicsContext, NSImage
    from Foundation import NSMakeSize

    bands, max_n = compose_icon(ICON_SEED)
    u = height / 14.0                      # tuned at 20 x 14, scales with it

    def draw(rect):
        ctx = NSGraphicsContext.currentContext().CGContext()
        cx = width / 2.0
        horizon = 3.1 * u                  # the sun sits on this line
        radius = min(cx - 0.7 * u, height - horizon - 1.2 * u)
        paint(ctx, bands, max_n, cx, horizon, radius / 183.0,
              ink=(0.0, 0.0, 0.0), hairline=0.62 * u, swell_ratio=1.4,
              half=True)
        Q.CGContextSetRGBStrokeColor(ctx, 0.0, 0.0, 0.0, 0.9)
        Q.CGContextSetLineWidth(ctx, 0.8 * u)
        Q.CGContextBeginPath(ctx)
        Q.CGContextMoveToPoint(ctx, 0.2 * u, horizon)
        Q.CGContextAddLineToPoint(ctx, width - 0.2 * u, horizon)
        Q.CGContextStrokePath(ctx)
        return True

    img = NSImage.imageWithSize_flipped_drawingHandler_(
        NSMakeSize(width, height), False, draw)
    img.setTemplate_(True)
    return img
