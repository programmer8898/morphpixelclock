#!/usr/bin/env python3
"""
Comprehensive pixel-level simulation of ALL digit transitions at stroke=2.

Simulates the exact morph engine logic step by step, tracking each pixel
in a 2D canvas. Detects and reports any unexpected artifacts (pixels that
shouldn't be there based on the target digit's segment mask, or pixels
persisting from the old digit that should have been erased).
"""

# ================================================================
# Replicate the exact constants from morphing_clock.py
# ================================================================
sA, sB, sC, sD, sE, sF, sG = range(7)

segH = 9
segW = 8
MAX_STROKE = 1

digitBits = [
    0b11111100,  # 0
    0b01100000,  # 1
    0b11011010,  # 2
    0b11110010,  # 3
    0b01100110,  # 4
    0b10110110,  # 5
    0b10111110,  # 6
    0b11100000,  # 7
    0b11111110,  # 8
    0b11110110,  # 9
]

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

_BUILDING = {
    2: {sA, sG, sD},
    4: {sB},
    5: {sA, sD, sE},
    6: {sF, sB},
    8: {sD, sG},
}


# ================================================================
# Simulated canvas
# ================================================================
CANVAS_W = 20
CANVAS_H = 25  # 0..20 (y=segH*2+2 + margin)

class SimCanvas:
    """Simulates the LED matrix for one digit."""

    def __init__(self):
        self.pixels = {}  # (x, y) -> (r, g, b)

    def SetPixel(self, x, y, r, g, b):
        if r == 0 and g == 0 and b == 0:
            self.pixels.pop((x, y), None)
        else:
            self.pixels[(x, y)] = (r, g, b)

    def get(self, x, y):
        return self.pixels.get((x, y), None)

    def has_pixel(self, x, y):
        return (x, y) in self.pixels

    def clear(self):
        self.pixels = {}


class SimColor:
    def __init__(self, r, g, b):
        self.red = r
        self.green = g
        self.blue = b

    def __repr__(self):
        return f"Color({self.red},{self.green},{self.blue})"


COLOR_ON = SimColor(255, 255, 0)
COLOR_BLACK = SimColor(0, 0, 0)


# ================================================================
# Simulated Digit (replicating the exact morph engine)
# ================================================================
class SimDigit:
    def __init__(self, canvas, value, x, y, stroke=2, color=COLOR_ON):
        self.c = canvas
        self.v = value
        self.x = x
        self.y = y
        self.stroke_width = max(1, stroke)
        self.color = color
        self.black = COLOR_BLACK
        self._morph = None

    def is_morphing(self):
        return self._morph is not None

    # ---- Low-level drawing (EXACT match) ----

    def _px(self, x, y, c):
        """EXACT _px from morphing_clock.py."""
        start = -((self.stroke_width - 1) // 2)
        for dx in range(start, self.stroke_width + start):
            for dy in range(start, self.stroke_width + start):
                self.c.SetPixel(
                    self.x + x + dx,
                    self.y - y + dy,
                    c.red, c.green, c.blue
                )

    def _line(self, x0, y0, x1, y1, c):
        """EXACT _line from morphing_clock.py (Bresenham)."""
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self._px(x0, y0, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def _seg(self, s, c):
        """EXACT _seg from morphing_clock.py (with clipped boundaries for stroke>1)."""
        if s == sA:
            self._line(1, segH*2+2, segW, segH*2+2, c)
        elif s == sB:
            if self.stroke_width > 1:
                self._line(segW+1, segH*2+1, segW+1, segH+3, c)
            else:
                self._line(segW+1, segH*2+1, segW+1, segH+2, c)
        elif s == sC:
            if self.stroke_width > 1:
                self._line(segW+1, 2, segW+1, segH, c)
            else:
                self._line(segW+1, 1, segW+1, segH, c)
        elif s == sD:
            self._line(1, 0, segW, 0, c)
        elif s == sE:
            if self.stroke_width > 1:
                self._line(0, 2, 0, segH, c)
            else:
                self._line(0, 1, 0, segH, c)
        elif s == sF:
            if self.stroke_width > 1:
                self._line(0, segH*2+1, 0, segH+3, c)
            else:
                self._line(0, segH*2+1, 0, segH+2, c)
        elif s == sG:
            self._line(1, segH+1, segW, segH+1, c)

    def clear_digit_area(self):
        """EXACT clear_digit_area from morphing_clock.py."""
        min_x = -MAX_STROKE
        max_x = segW + 2 + MAX_STROKE
        min_y = -MAX_STROKE
        max_y = segH * 2 + 2 + MAX_STROKE
        for px in range(min_x, max_x + 1):
            for py in range(min_y, max_y + 1):
                self._px(px, py, self.black)

    def draw_static_digit(self, value):
        """EXACT draw_static_digit."""
        self.clear_digit_area()
        for s in DIGIT_SEGMENTS[value]:
            self._seg(s, self.color)
        self.v = value

    def Draw(self, value=None):
        """EXACT Draw."""
        if value is None:
            value = self.v
        mask = digitBits[value]
        for i, s in enumerate([sA, sB, sC, sD, sE, sF, sG]):
            if mask & (1 << (7 - i)):
                self._seg(s, self.color)
        self.v = value

    # ---- Common segment redraw (EXACT match) ----

    def _redraw_common_segments(self, old_val, target, exclude=None):
        """EXACT _redraw_common_segments from morphing_clock.py."""
        if self.stroke_width <= 1:
            return
        common = set(DIGIT_SEGMENTS[old_val]) & set(DIGIT_SEGMENTS[target])
        if exclude:
            common -= exclude

        target_set = set(DIGIT_SEGMENTS[target])
        has_D = sD in target_set
        has_G = sG in target_set

        for s in common:
            if s == sC and not has_D:
                self._line(segW + 1, 2, segW + 1, segH, self.color)
            elif s == sE and not has_D:
                self._line(0, 2, 0, segH, self.color)
            elif s == sB and not has_G:
                self._line(segW + 1, segH + 3, segW + 1, segH * 2 + 1, self.color)
            elif s == sF and not has_G:
                self._line(0, segH + 3, 0, segH * 2 + 1, self.color)
            else:
                self._seg(s, self.color)

    # ---- Morph (EXACT match) ----

    def Morph(self, new_value):
        """EXACT Morph from morphing_clock.py."""
        if new_value == self.v:
            return

        if self.stroke_width > 1:
            old = set(DIGIT_SEGMENTS[self.v])
            target = set(DIGIT_SEGMENTS[new_value])
            touched = self._TOUCHED.get(new_value, set())
            for s in old - touched - target:
                self._seg(s, self.black)

            # Pre-erase old stroke expansion artifacts
            black = self.black
            hs = -((self.stroke_width - 1) // 2)
            if sD not in target:
                for dx in range(hs, self.stroke_width + hs):
                    self.c.SetPixel(
                        self.x + segW + 1 + dx, self.y - 0,
                        black.red, black.green, black.blue)
            if sG not in target:
                for dx in range(hs, self.stroke_width + hs):
                    self.c.SetPixel(
                        self.x + segW + 1 + dx, self.y - 10,
                        black.red, black.green, black.blue)

        self._morph = {
            'target': new_value,
            'old_value': self.v,
            'step': 0,
        }

    _TOUCHED = _TOUCHED

    @staticmethod
    def _max_steps(target):
        if target in (1, 7, 9):
            return segW + 2
        if target in (4, 5):
            return segW
        return segW + 1

    _BUILDING = _BUILDING

    # ---- Step morph functions (EXACT match) ----

    def _step_morph_to_1(self, step):
        i = step
        self._line(i - self.stroke_width, 1,
                   i - self.stroke_width, segH, self.black)
        self._line(i, 1, i, segH, self.color)
        self._line(i - self.stroke_width, segH * 2 + 1,
                   i - self.stroke_width, segH + 2, self.black)
        self._line(i, segH * 2 + 1, i, segH + 2, self.color)
        hs = -((self.stroke_width - 1) // 2)
        for hdx in range(hs, self.stroke_width + hs):
            self.c.SetPixel(self.x + i + hdx, self.y - (segH * 2 + 2), 0, 0, 0)
            self.c.SetPixel(self.x + i + hdx, self.y - 0, 0, 0, 0)
            self.c.SetPixel(self.x + i + hdx, self.y - (segH + 1), 0, 0, 0)
            self.c.SetPixel(self.x + 1 + i + hdx, self.y - (segH * 2 + 2), 0, 0, 0)
            self.c.SetPixel(self.x + 1 + i + hdx, self.y - 0, 0, 0, 0)
            self.c.SetPixel(self.x + 1 + i + hdx, self.y - (segH + 1), 0, 0, 0)

    def _step_morph_to_2(self, step):
        i = step
        if i < segW:
            self._line(segW - i, segH * 2 + 2, segW, segH * 2 + 2, self.color)
            self._line(segW - i, segH + 1, segW, segH + 1, self.color)
            self._line(segW - i, 0, segW, 0, self.color)
        self._line(segW - i + self.stroke_width, 1,
                   segW - i + self.stroke_width, segH, self.black)
        self._line(segW - i, 1, segW - i, segH, self.color)

    def _step_morph_to_3(self, step):
        i = step
        self._line(i - (self.stroke_width - 1), 1,
                   i - (self.stroke_width - 1), segH, self.black)
        self._line(1 + i, 1, 1 + i, segH, self.color)

    def _step_morph_to_4(self, step):
        i = step
        self._px(segW - i, segH * 2 + 2, self.black)
        self._px(0, segH * 2 + 1 - i, self.color)
        self._px(1 + i, 0, self.black)
        self._px(segW + 1, segH * 2 + 1 - i, self.color)

    def _step_morph_to_5(self, step):
        i = step
        self._px(segW + 1, segH + 2 + i, self.black)
        self._line(segW - i, segH * 2 + 2, segW, segH * 2 + 2, self.color)
        self._line(segW - i, 0, segW, 0, self.color)
        self._px(0, segH - i, self.black)

    def _step_morph_to_6(self, step):
        i = step
        self._line(segW - i, 1, segW - i, segH, self.color)
        if i > 0:
            self._line(segW - i + self.stroke_width, 1,
                       segW - i + self.stroke_width, segH, self.black)
        self._px(0, segH * 2 + 1 - i, self.color)
        self._px(segW + 1, segH * 2 + 1 - i, self.black)

    def _step_morph_to_7(self, step):
        i = step
        self._line(i - self.stroke_width, 1,
                   i - self.stroke_width, segH, self.black)
        self._line(i, 1, i, segH, self.color)
        self._line(i - self.stroke_width, segH * 2 + 1,
                   i - self.stroke_width, segH + 2, self.black)
        self._line(i, segH * 2 + 1, i, segH + 2, self.color)
        hs = -((self.stroke_width - 1) // 2)
        for hdx in range(hs, self.stroke_width + hs):
            self.c.SetPixel(self.x + i + hdx, self.y - 0, 0, 0, 0)
            self.c.SetPixel(self.x + i + hdx, self.y - (segH + 1), 0, 0, 0)
            self.c.SetPixel(self.x + 1 + i + hdx, self.y - 0, 0, 0, 0)
            self.c.SetPixel(self.x + 1 + i + hdx, self.y - (segH + 1), 0, 0, 0)

    def _step_morph_to_8(self, step):
        i = step
        self._line(segW - i, segH * 2 + 1, segW - i, segH + 2, self.color)
        if i > 0:
            self._line(segW - i + self.stroke_width, segH * 2 + 1,
                       segW - i + self.stroke_width, segH + 2, self.black)
        self._line(segW - i, 1, segW - i, segH, self.color)
        if i > 0:
            self._line(segW - i + self.stroke_width, 1,
                       segW - i + self.stroke_width, segH, self.black)
        if i < segW:
            self._line(segW - i, 0, segW, 0, self.color)
            self._line(segW - i, segH + 1, segW, segH + 1, self.color)

    def _step_morph_to_9(self, step):
        i = step
        self._line(i - self.stroke_width, 1,
                   i - self.stroke_width, segH, self.black)
        self._line(i, 1, i, segH, self.color)

    def _step_morph_to_0(self, step, old_val):
        i = step
        if old_val == 1:
            self._line(segW - i, segH * 2 + 1, segW - i, segH + 2, self.color)
            if i > 0:
                self._line(segW - i + self.stroke_width, segH * 2 + 1,
                           segW - i + self.stroke_width, segH + 2, self.black)
            self._line(segW - i, 1, segW - i, segH, self.color)
            if i > 0:
                self._line(segW - i + self.stroke_width, 1,
                           segW - i + self.stroke_width, segH, self.black)
            if i < segW:
                self._px(segW - i, segH * 2 + 2, self.color)
            if i < segW:
                self._px(segW - i, 0, self.color)

        if old_val == 2:
            self._line(segW - i, segH * 2 + 1, segW - i, segH + 2, self.color)
            if i > 0:
                self._line(segW - i + self.stroke_width, segH * 2 + 1,
                           segW - i + self.stroke_width, segH + 2, self.black)
            self._px(1 + i, segH + 1, self.black)
            if i < segW:
                self._px(segW + 1, segH + 1 - i, self.color)

        if old_val == 3:
            self._line(segW - i, segH * 2 + 1, segW - i, segH + 2, self.color)
            if i > 0:
                self._line(segW - i + self.stroke_width, segH * 2 + 1,
                           segW - i + self.stroke_width, segH + 2, self.black)
            self._line(segW - i, 1, segW - i, segH, self.color)
            if i > 0:
                self._line(segW - i + self.stroke_width, 1,
                           segW - i + self.stroke_width, segH, self.black)
            self._px(segW - i, segH + 1, self.black)

        if old_val == 5:
            if i < segW:
                if i > 0:
                    self._line(1 + i - (self.stroke_width - 1),
                               segH * 2 + 1,
                               1 + i - (self.stroke_width - 1),
                               segH + 2, self.black)
                self._line(2 + i, segH * 2 + 1, 2 + i, segH + 2, self.color)

        if old_val in (5, 9):
            if i < segW:
                self._px(segW - i, segH + 1, self.black)
                self._px(0, segH - i, self.color)

    def morph_tick(self):
        """EXACT morph_tick from morphing_clock.py."""
        if self._morph is None:
            return False

        m = self._morph
        target = m['target']
        step = m['step']
        old_val = m['old_value']

        if target == 0:
            self._step_morph_to_0(step, old_val)
        elif target == 1:
            self._step_morph_to_1(step)
        elif target == 2:
            self._step_morph_to_2(step)
        elif target == 3:
            self._step_morph_to_3(step)
        elif target == 4:
            self._step_morph_to_4(step)
        elif target == 5:
            self._step_morph_to_5(step)
        elif target == 6:
            self._step_morph_to_6(step)
        elif target == 7:
            self._step_morph_to_7(step)
        elif target == 8:
            self._step_morph_to_8(step)
        elif target == 9:
            self._step_morph_to_9(step)

        self._redraw_common_segments(old_val, target,
                                     exclude=self._BUILDING.get(target))

        m['step'] += 1
        if m['step'] >= self._max_steps(target):
            self.draw_static_digit(target)
            self._morph = None
            return False
        return True


# ================================================================
# Segment mask checking
# ================================================================
def expected_pixels_at(digit_val, stroke):
    """Compute the set of (x,y) pixels that should be ON for a digit at stroke width."""
    result = set()
    # Temporary canvas to draw the digit
    c = SimCanvas()
    d = SimDigit(c, digit_val, 0, 20, stroke=stroke)
    d.clear_digit_area()
    d.Draw(digit_val)
    for (x, y), color in c.pixels.items():
        result.add((x, y))
    return result


def check_artifacts(canvas, digit, stroke, step_desc):
    """
    Scan for artifacts:
    1. Unexpected pixels at y=0 (D area) when D not in target
    2. Unexpected pixels at y=10 (G area) when G not in target
    3. Pixels outside digit bounding box (shouldn't happen)
    4. Ghost pixels from segments that should have been erased
    """
    artifacts = []

    digit_x0 = digit.x
    digit_x1 = digit.x + segW + 1 + MAX_STROKE
    digit_y0 = digit.y - (segH * 2 + 2 + MAX_STROKE)
    digit_y1 = digit.y + MAX_STROKE

    for (x, y), color in sorted(canvas.pixels.items()):
        local_x = x - digit.x
        local_y = digit.y - y  # convert to digit coords (y=0 at bottom)

        # Check y=0 (D area) when D not in target
        if digit._morph:
            target = digit._morph['target']
            target_segs = set(DIGIT_SEGMENTS[target])
            if sD not in target_segs and local_y == 0 and 0 <= local_x <= segW + 1:
                # This should NOT have any pixel when D is not in target
                artifacts.append(f"  ARTIFACT at step={step_desc}: UNEXPECTED pixel at y=0 (D area), local=({local_x},{local_y}), screen=({x},{y})")
        else:
            # Not morphing - digit should be clean
            pass

        # Check y=10 (G area) when G not in target
        if digit._morph:
            target = digit._morph['target']
            target_segs = set(DIGIT_SEGMENTS[target])
            if sG not in target_segs and local_y == segH + 1 and 0 <= local_x <= segW + 1:
                artifacts.append(f"  ARTIFACT at step={step_desc}: UNEXPECTED pixel at y=10 (G area), local=({local_x},{local_y}), screen=({x},{y})")

    return artifacts


def run_transition(old_val, new_val, stroke=2):
    """Run a single transition and detect artifacts."""
    canvas = SimCanvas()
    digit = SimDigit(canvas, old_val, 0, 20, stroke=stroke)
    digit.clear_digit_area()
    digit.Draw(old_val)

    max_steps = digit._max_steps(new_val)
    all_artifacts = []

    digit.Morph(new_val)
    step = 0
    while digit.is_morphing():
        digit.morph_tick()
        step += 1
        artifacts = check_artifacts(canvas, digit, stroke, f"{step}/{digit._max_steps(new_val)}")
        all_artifacts.extend(artifacts)

    # After morph completes, check final state
    final_artifacts = check_artifacts(canvas, digit, stroke, "final")
    all_artifacts.extend(final_artifacts)

    # Verify final digit matches expected
    final_segs = set(DIGIT_SEGMENTS[new_val])

    # Check that we don't have extra segments
    for (x, y), color in list(canvas.pixels.items()):
        local_x = x - digit.x
        local_y = digit.y - y

        # Check if this pixel could belong to a segment
        # A: y=20 (segH*2+2), x=1..segW
        if local_y == segH * 2 + 2 and 1 <= local_x <= segW:
            if sA not in final_segs:
                all_artifacts.append(f"  POST-MORPH ARTIFACT: A-segment pixel at ({local_x},{local_y}) but target {new_val} has no A")
        # B: x=segW+1, y=11..19 (segH+2..segH*2+1)
        elif local_x == segW + 1 and segH + 2 <= local_y <= segH * 2 + 1:
            if sB not in final_segs:
                all_artifacts.append(f"  POST-MORPH ARTIFACT: B-segment pixel at ({local_x},{local_y}) but target {new_val} has no B")
        # C: x=segW+1, y=1..segH
        elif local_x == segW + 1 and 1 <= local_y <= segH:
            if sC not in final_segs:
                all_artifacts.append(f"  POST-MORPH ARTIFACT: C-segment pixel at ({local_x},{local_y}) but target {new_val} has no C")
        # D: y=0, x=1..segW
        elif local_y == 0 and 1 <= local_x <= segW:
            if sD not in final_segs:
                all_artifacts.append(f"  POST-MORPH ARTIFACT: D-segment pixel at ({local_x},{local_y}) but target {new_val} has no D")
        # E: x=0, y=1..segH
        elif local_x == 0 and 1 <= local_y <= segH:
            if sE not in final_segs:
                all_artifacts.append(f"  POST-MORPH ARTIFACT: E-segment pixel at ({local_x},{local_y}) but target {new_val} has no E")
        # F: x=0, y=11..19 (segH+2..segH*2+1)
        elif local_x == 0 and segH + 2 <= local_y <= segH * 2 + 1:
            if sF not in final_segs:
                all_artifacts.append(f"  POST-MORPH ARTIFACT: F-segment pixel at ({local_x},{local_y}) but target {new_val} has no F")
        # G: y=10 (segH+1), x=1..segW
        elif local_y == segH + 1 and 1 <= local_x <= segW:
            if sG not in final_segs:
                all_artifacts.append(f"  POST-MORPH ARTIFACT: G-segment pixel at ({local_x},{local_y}) but target {new_val} has no G")

    # Also check that all expected segments are present (with some tolerance for stroke expansion)
    missing = []
    for seg in final_segs:
        # Check if seg has any pixel
        has_any = False
        for (x, y), color in canvas.pixels.items():
            local_x = x - digit.x
            local_y = digit.y - y
            if seg == sA and local_y == segH * 2 + 2 and 1 <= local_x <= segW:
                has_any = True
                break
            elif seg == sB and local_x == segW + 1 and segH + 2 <= local_y <= segH * 2 + 1:
                has_any = True
                break
            elif seg == sC and local_x == segW + 1 and 1 <= local_y <= segH:
                has_any = True
                break
            elif seg == sD and local_y == 0 and 1 <= local_x <= segW:
                has_any = True
                break
            elif seg == sE and local_x == 0 and 1 <= local_y <= segH:
                has_any = True
                break
            elif seg == sF and local_x == 0 and segH + 2 <= local_y <= segH * 2 + 1:
                has_any = True
                break
            elif seg == sG and local_y == segH + 1 and 1 <= local_x <= segW:
                has_any = True
                break
        if not has_any:
            missing.append(f"  MISSING: Segment {seg} ({['A','B','C','D','E','F','G'][seg]}) not found after {old_val}→{new_val}")

    return all_artifacts, missing


def main():
    stroke = 2
    print(f"=" * 72)
    print(f"COMPREHENSIVE MORPH TRANSITION SIMULATION (stroke={stroke})")
    print(f"=" * 72)

    # Run all 10 digit transitions
    all_errors = []
    transitions = [
        (0, 1), (1, 2), (2, 3), (3, 4), (4, 5),
        (5, 6), (6, 7), (7, 8), (8, 9), (9, 0),
    ]

    # Also check reverse transitions (0→9, 9→8, etc.)
    reverse_transitions = [
        (1, 0), (2, 1), (3, 2), (4, 3), (5, 4),
        (6, 5), (7, 6), (8, 7), (9, 8), (0, 9),
    ]

    all_transitions = transitions + reverse_transitions

    for old_val, new_val in all_transitions:
        artifacts, missing = run_transition(old_val, new_val, stroke)
        label = f"{old_val} → {new_val}"
        if not artifacts and not missing:
            print(f"  ✓ {label}: CLEAN (no artifacts)")
        else:
            print(f"  ✗ {label}: {len(artifacts)} artifacts, {len(missing)} missing segments")
            for a in artifacts:
                print(a)
            for m in missing:
                print(m)
            all_errors.append((label, artifacts, missing))

    print()
    if all_errors:
        print(f"FAILED: {len(all_errors)} transitions have artifacts!")
        for label, art, miss in all_errors:
            print(f"  - {label}: {len(art)} artifacts, {len(miss)} missing")
    else:
        print(f"ALL {len(all_transitions)} transitions CLEAN — no artifacts detected!")

    print()

    # DEEP scan: scan every intermediate step for all transitions
    print("=" * 72)
    print("DEEP SCAN: checking every intermediate step for y=0 and y=10 artifacts")
    print("=" * 72)

    deep_errors = []
    for old_val, new_val in all_transitions:
        canvas = SimCanvas()
        digit = SimDigit(canvas, old_val, 0, 20, stroke=stroke)
        digit.clear_digit_area()
        digit.Draw(old_val)

        digit.Morph(new_val)
        step = 0
        step_artifacts = []
        target = new_val
        target_segs = set(DIGIT_SEGMENTS[target])

        while digit.is_morphing():
            digit.morph_tick()
            step += 1

            # Check y=0
            if sD not in target_segs:
                for x in range(digit.x - 1, digit.x + segW + 3):
                    for y in [digit.y]:  # y=0 in digit coords
                        if canvas.has_pixel(x, y):
                            local_x = x - digit.x
                            step_artifacts.append(
                                f"  y=0 artifact at step {step}/{digit._max_steps(target)}: "
                                f"local=({local_x},0), screen=({x},{y})"
                            )

            # Check y=10
            if sG not in target_segs:
                for x in range(digit.x - 1, digit.x + segW + 3):
                    for y in [digit.y - 10]:  # y=10 in digit coords
                        if canvas.has_pixel(x, y):
                            local_x = x - digit.x
                            step_artifacts.append(
                                f"  y=10 artifact at step {step}/{digit._max_steps(target)}: "
                                f"local=({local_x},10), screen=({x},{y})"
                            )

        if step_artifacts:
            deep_errors.append((f"{old_val}→{new_val}", step_artifacts))
            print(f"  ✗ {old_val}→{new_val}: {len(step_artifacts)} intermediate artifacts!")
            for a in step_artifacts:
                print(a)
        else:
            print(f"  ✓ {old_val}→{new_val}: all intermediate steps CLEAN")

    print()
    if deep_errors:
        print(f"FAILED DEEP SCAN: {len(deep_errors)} transitions have intermediate artifacts!")
        for label, arts in deep_errors:
            print(f"  - {label}: {len(arts)} artifacts")
    else:
        print(f"DEEP SCAN PASSED: no intermediate artifacts in any transition!")


if __name__ == "__main__":
    main()
