#!/usr/bin/env python3
"""
Morph Pixel Dump — Simulate the 5→6 transition offline.

Dumps a pixel-by-pixel ASCII rendering of every morph step for
stroke widths 1, 2, and 3 so you can compare exact pixel positions.

This matches the current morph engine: C→E sweep + F build + B erase.

Usage:
    python scripts/morph_pixel_dump.py
"""

# ── Segment IDs ──────────────────────────────────────────────────────────
sA, sB, sC, sD, sE, sF, sG = range(7)
segH = 9
segW = 8

# ── Digit segment masks ──────────────────────────────────────────────────
DIGIT_SEGMENTS = {
    0: [sA, sB, sC, sD, sE, sF],
    1: [sB, sC],
    2: [sA, sB, sG, sE, sD],
    3: [sA, sB, sC, sD, sG],
    4: [sF, sG, sB, sC],
    5: [sA, sF, sG, sC, sD],
    6: [sA, sF, sG, sC, sD, sE],
    7: [sA, sB, sC],
    8: [sA, sB, sC, sD, sE, sF, sG],
    9: [sA, sB, sC, sD, sF, sG],
}

# ── New BUILDING and TOUCHED (matching deployed code) ────────────────────
_BUILDING = {
    2: {sA, sG, sD},
    4: {sB},
    5: {sA, sD, sE},
    6: {sF, sB},
    8: {sD, sG},
}

_TOUCHED = {
    0: {sA, sB, sC, sD, sE, sF, sG},
    1: {sA, sB, sC, sD, sE, sF, sG},
    2: {sA, sC, sD, sE, sG},
    3: {sC, sE},
    4: {sA, sD, sF},
    5: {sA, sB, sD},
    6: {sB, sC, sE, sF},
    7: {sB, sC, sD, sE, sF, sG},
    8: {sB, sC, sD, sE, sF, sG},
    9: {sC, sE},
}


class PixelBuffer:
    """Virtual 2D pixel buffer that mirrors the LED matrix operations."""

    def __init__(self, width=10, height=21):
        self.w = width   # local x: 0..segW+1 = 0..9
        self.h = height  # local y: 0..segH*2+2 = 0..20
        self.pad = 2
        self._buf = [[False] * (self.w + 2 * self.pad)
                     for _ in range(self.h + 2 * self.pad)]

    def _sx(self, x):
        return x + self.pad

    def _sy(self, y):
        return (self.h - 1 - y) + self.pad

    def set_pixel(self, x, y, on=True):
        sx, sy = self._sx(x), self._sy(y)
        if 0 <= sx < self.w + 2 * self.pad and 0 <= sy < self.h + 2 * self.pad:
            self._buf[sy][sx] = on

    def set_block(self, x, y, stroke, on=True):
        start = -((stroke - 1) // 2)
        for dx in range(start, stroke + start):
            for dy in range(start, stroke + start):
                self.set_pixel(x + dx, y + dy, on)

    def clear(self):
        for row in self._buf:
            for i in range(len(row)):
                row[i] = False

    def dump_ascii(self, label=""):
        lines = []
        if label:
            lines.append(f"─── {label} ───")
        for row_idx in range(len(self._buf) - 1, -1, -1):
            row = self._buf[row_idx]
            line = "".join("██" if p else "  " for p in row)
            lines.append(line)
        return "\n".join(lines)


class SimDigit:
    def __init__(self, stroke_width=1):
        self.buf = PixelBuffer()
        self.stroke_width = stroke_width
        self.v = 0
        self._morph = None

    def _px(self, x, y, on):
        self.buf.set_block(x, y, self.stroke_width, on)

    def _line(self, x0, y0, x1, y1, on):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self._px(x0, y0, on)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def _seg(self, s, on):
        if s == sA:
            self._line(1, segH * 2 + 2, segW, segH * 2 + 2, on)
        elif s == sB:
            self._line(segW + 1, segH * 2 + 1, segW + 1, segH + 2, on)
        elif s == sC:
            self._line(segW + 1, 1, segW + 1, segH, on)
        elif s == sD:
            self._line(1, 0, segW, 0, on)
        elif s == sE:
            self._line(0, 1, 0, segH, on)
        elif s == sF:
            self._line(0, segH * 2 + 1, 0, segH + 2, on)
        elif s == sG:
            self._line(1, segH + 1, segW, segH + 1, on)

    def draw_static_digit(self, value):
        self.buf.clear()
        for s in DIGIT_SEGMENTS[value]:
            self._seg(s, True)
        self.v = value

    @staticmethod
    def _max_steps(target):
        if target in (1, 7, 9):
            return segW + 2
        if target in (4, 5):
            return segW
        return segW + 1

    def Morph(self, new_value):
        if new_value == self.v:
            return
        if self.stroke_width > 1:
            old = set(DIGIT_SEGMENTS[self.v])
            target = set(DIGIT_SEGMENTS[new_value])
            touched = _TOUCHED.get(new_value, set())
            for s in old - touched - target:
                self._seg(s, False)
        self._morph = {'target': new_value, 'old_value': self.v, 'step': 0}

    def _redraw_common(self, old_val, target):
        if self.stroke_width <= 1:
            return
        common = set(DIGIT_SEGMENTS[old_val]) & set(DIGIT_SEGMENTS[target])
        exclude = _BUILDING.get(target)
        if exclude:
            common -= exclude
        for s in common:
            self._seg(s, True)

    def morph_tick(self):
        if self._morph is None:
            return False
        m = self._morph
        target = m['target']
        step = m['step']
        old_val = m['old_value']

        if target == 0:
            self._step_to_0(step, old_val)
        elif target == 1:
            self._step_to_1(step)
        elif target == 2:
            self._step_to_2(step)
        elif target == 3:
            self._step_to_3(step)
        elif target == 4:
            self._step_to_4(step)
        elif target == 5:
            self._step_to_5(step)
        elif target == 6:
            self._step_to_6(step)
        elif target == 7:
            self._step_to_7(step)
        elif target == 8:
            self._step_to_8(step)
        elif target == 9:
            self._step_to_9(step)

        self._redraw_common(old_val, target)
        m['step'] += 1
        if m['step'] >= self._max_steps(target):
            self.draw_static_digit(target)
            self._morph = None
            return False
        return True

    # ── Morph functions matching deployed code ───────────────────────────

    def _step_to_2(self, step):
        i = step
        if i < segW:
            self._line(segW - i, segH * 2 + 2, segW, segH * 2 + 2, True)  # A grows
            self._line(segW - i, segH + 1, segW, segH + 1, True)          # G grows
            self._line(segW - i, 0, segW, 0, True)                         # D grows
        self._line(segW + 1 - i, 1, segW + 1 - i, segH, False)
        self._line(segW - i, 1, segW - i, segH, True)

    def _step_to_3(self, step):
        i = step
        self._line(0 + i, 1, 0 + i, segH, False)
        self._line(1 + i, 1, 1 + i, segH, True)

    def _step_to_4(self, step):
        i = step
        self._px(segW - i, segH * 2 + 2, False)
        self._px(0, segH * 2 + 1 - i, True)
        self._px(1 + i, 0, False)
        self._px(segW + 1, segH * 2 + 1 - i, True)

    def _step_to_5(self, step):
        i = step
        self._px(segW + 1, segH + 2 + i, False)
        self._line(segW - i, segH * 2 + 2, segW, segH * 2 + 2, True)
        self._line(segW - i, 0, segW, 0, True)
        self._px(0, segH - i, False)

    def _step_to_6(self, step):
        """C→E sweep + F build + B erase (matching deployed code)."""
        i = step
        # Original C→E sweep
        self._line(segW - i, 1, segW - i, segH, True)
        if i > 0:
            self._line(segW - i + 1, 1, segW - i + 1, segH, False)
        # Build F top→bottom
        self._px(0, segH * 2 + 1 - i, True)
        # Erase B top→bottom
        self._px(segW + 1, segH * 2 + 1 - i, False)

    def _step_to_7(self, step):
        i = step
        self._line(i - 1, 1, i - 1, segH, False)
        self._line(i, 1, i, segH, True)
        self._line(i - 1, segH * 2 + 1, i - 1, segH + 2, False)
        self._line(i, segH * 2 + 1, i, segH + 2, True)
        self._px(1 + i, 0, False)
        self._px(1 + i, segH + 1, False)

    def _step_to_8(self, step):
        i = step
        self._line(segW - i, segH * 2 + 1, segW - i, segH + 2, True)
        if i > 0:
            self._line(segW - i + 1, segH * 2 + 1, segW - i + 1, segH + 2, False)
        self._line(segW - i, 1, segW - i, segH, True)
        if i > 0:
            self._line(segW - i + 1, 1, segW - i + 1, segH, False)
        if i < segW:
            self._line(segW - i, 0, segW, 0, True)
            self._line(segW - i, segH + 1, segW, segH + 1, True)

    def _step_to_9(self, step):
        i = step
        self._line(i - 1, 1, i - 1, segH, False)
        self._line(i, 1, i, segH, True)

    def _step_to_1(self, step):
        i = step
        self._line(i - 1, 1, i - 1, segH, False)
        self._line(i, 1, i, segH, True)
        self._line(i - 1, segH * 2 + 1, i - 1, segH + 2, False)
        self._line(i, segH * 2 + 1, i, segH + 2, True)
        self._px(1 + i, segH * 2 + 2, False)
        self._px(1 + i, 0, False)
        self._px(1 + i, segH + 1, False)

    def _step_to_0(self, step, old_val):
        i = step
        if old_val == 1:
            self._line(segW - i, segH * 2 + 1, segW - i, segH + 2, True)
            if i > 0:
                self._line(segW - i + 1, segH * 2 + 1, segW - i + 1, segH + 2, False)
            self._line(segW - i, 1, segW - i, segH, True)
            if i > 0:
                self._line(segW - i + 1, 1, segW - i + 1, segH, False)
            if i < segW:
                self._px(segW - i, segH * 2 + 2, True)
            if i < segW:
                self._px(segW - i, 0, True)
        if old_val == 2:
            self._line(segW - i, segH * 2 + 1, segW - i, segH + 2, True)
            if i > 0:
                self._line(segW - i + 1, segH * 2 + 1, segW - i + 1, segH + 2, False)
            self._px(1 + i, segH + 1, False)
            if i < segW:
                self._px(segW + 1, segH + 1 - i, True)
        if old_val == 3:
            self._line(segW - i, segH * 2 + 1, segW - i, segH + 2, True)
            if i > 0:
                self._line(segW - i + 1, segH * 2 + 1, segW - i + 1, segH + 2, False)
            self._line(segW - i, 1, segW - i, segH, True)
            if i > 0:
                self._line(segW - i + 1, 1, segW - i + 1, segH, False)
            self._px(segW - i, segH + 1, False)
        if old_val == 5:
            if i < segW:
                if i > 0:
                    self._line(1 + i, segH * 2 + 1, 1 + i, segH + 2, False)
                self._line(2 + i, segH * 2 + 1, 2 + i, segH + 2, True)
        if old_val in (5, 9):
            if i < segW:
                self._px(segW - i, segH + 1, False)
                self._px(0, segH - i, True)


# ── Coordinate tracer ────────────────────────────────────────────────────
def trace_coords(stroke):
    """Return a dict {step: [(x1,y1,action), ...]} for 5→6 morph."""
    d = SimDigit(stroke_width=stroke)
    d.draw_static_digit(5)
    d.Morph(6)
    steps = {}
    # Activate tracing by replacing _px temporarily
    orig_px = SimDigit._px
    traces = {}
    def traced_px(self, x, y, on):
        nonlocal traces
        step_num = self._morph['step'] if self._morph else -1
        if step_num not in traces:
            traces[step_num] = []
        traces[step_num].append((x, y, 'ON' if on else 'OFF'))
        orig_px(self, x, y, on)
    SimDigit._px = traced_px
    try:
        while d.morph_tick():
            pass
    finally:
        SimDigit._px = orig_px
    return traces


def print_trace_analysis(traces):
    """Pretty-print the coordinate trace with x-ranges at each step."""
    print()
    print("=" * 70)
    print("  PIXEL COORDINATE TRACE (5→6)")
    print("  Each step: which (x, y) pixels were SET or CLEARED")
    print("=" * 70)
    for step in sorted(traces.keys()):
        ons = [(x, y) for x, y, a in traces[step] if a == 'ON']
        offs = [(x, y) for x, y, a in traces[step] if a == 'OFF']
        x_ons = sorted(set(x for x, _ in ons))
        x_offs = sorted(set(x for x, _ in offs))
        label = f"INIT" if step < 0 else f"step {step}"
        print(f"\n  {label}:")
        if x_ons:
            print(f"    SET   at x={x_ons}  ({len(ons)} pixels)")
        if x_offs:
            print(f"    CLEAR at x={x_offs}  ({len(offs)} pixels)")


# ── Main ─────────────────────────────────────────────────────────────────
def run_morph(from_val, to_val, stroke, label=""):
    d = SimDigit(stroke_width=stroke)
    d.draw_static_digit(from_val)
    d.Morph(to_val)
    frames = []
    frames.append((f"{label} step INIT (digit {from_val})", d.buf.dump_ascii()))
    while d.morph_tick():
        step = d._morph['step'] - 1 if d._morph else "final"
        frames.append((f"{label} step {step}", d.buf.dump_ascii()))
    frames.append((f"{label} step FINAL (digit {to_val})", d.buf.dump_ascii()))
    return frames


def print_side_by_side(f1, f2, f3, l1="stk=1", l2="stk=2", l3="stk=3"):
    max_f = max(len(f1), len(f2), len(f3))
    for seq in [f1, f2, f3]:
        while len(seq) < max_f:
            seq.append((seq[-1][0] if seq else "", ""))
    for i in range(max_f):
        la, a1 = f1[i] if i < len(f1) else ("", "")
        lb, a2 = f2[i] if i < len(f2) else ("", "")
        lc, a3 = f3[i] if i < len(f3) else ("", "")
        print(f"{'─' * 70}")
        print(f"  {la:<35s}  {lb:<35s}  {lc:<35s}")
        print(f"{'─' * 70}")
        lines1 = a1.split("\n") if a1 else []
        lines2 = a2.split("\n") if a2 else []
        lines3 = a3.split("\n") if a3 else []
        max_l = max(len(lines1), len(lines2), len(lines3))
        while len(lines1) < max_l: lines1.append("")
        while len(lines2) < max_l: lines2.append("")
        while len(lines3) < max_l: lines3.append("")
        for r in range(max_l):
            print(f"{lines1[r]:<35s}  {lines2[r]:<35s}  {lines3[r]:<35s}")
        print()


if __name__ == "__main__":
    print("=" * 70)
    print("  MORPH 5 → 6 — PIXEL-BY-PIXEL FRAME DUMP")
    print("  C→E sweep + F build + B erase")
    print("  Stroke 1 | Stroke 2 | Stroke 3")
    print("=" * 70)
    print()
    print("  Coordinate system: x=0..9, y=0(bottom)..20(top)")
    print("  ██=ON")
    print()

    f1 = run_morph(5, 6, 1, "stk=1")
    f2 = run_morph(5, 6, 2, "stk=2")
    f3 = run_morph(5, 6, 3, "stk=3")
    print_side_by_side(f1, f2, f3)

    print("=" * 70)
    print("  COORDINATE ANALYSIS")
    print("=" * 70)
    print()
    print("  For stroke=2, the C→E sweep:")
    print("  - Draws at x=segW-i (8→0) — 2px wide due to stroke expansion [0,1]")
    print("  - Erases at x=segW+1-i (9→1) — 2px wide")
    print("  - C at x=9 is restored by _redraw_common after each step")
    print()
    print("  Key issue for stroke=2:")
    print("  - _px expansion is [0,1] (right-leaning)")
    print("  - Draw at x=8 covers x=8,9 — overlaps C at x=9,10")
    print("  - At step 0: block at x=8-9 blends with C at x=9-10 → looks 3px wide")
    print("  - At step 1: block at x=7-8, C at x=9-10 → block appears 2px wide, separated")
    print("  - The visual transition from '3px blended' to '2px separated' creates the")
    print("    perception that only 1px (x=8) is 'moving' — the overlap absorbed the 2nd px")
    print("=" * 70)
