"""
Exact MorphingClockQ Digit port
Faithful to Digit.h / Digit.cpp
STEP-BASED animation (non-blocking — one step per frame)
Optional stroke width: 1, 2, 3
"""

import time
from rgbmatrix import graphics
from ...core.layout import TIME_AREA

# ----------------------------
# Segment IDs (Arduino exact)
# ----------------------------
sA, sB, sC, sD, sE, sF, sG = range(7)

segH = 6
segW = segH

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

# Segment map for cleanup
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

# Maximum stroke width for clearing
MAX_STROKE = 3


class MorphingClock:
    """Manages a set of morphing digits for displaying time."""

    def __init__(self, width, height, stroke_width=1, anim_speed=0.003, flash_enabled=True):
        self.width = width
        self.height = height
        self.stroke_width = stroke_width
        self.anim_speed = anim_speed      # Seconds per frame (lower = faster)
        self.flash_enabled = flash_enabled  # Brief white flash at morph start
        self.flash_color = graphics.Color(255, 255, 255)  # Flash color (bright white)
        self.digits = []
        self._create_digits()

    def _create_digits(self):
        """Create the morphing digits in the correct positions.

        The digits are horizontally centered within TIME_AREA and vertically
        anchored so they always live inside the TIME band (y 21..37).
        """
        stroke = self.stroke_width

        # Keep the overall time width similar for all stroke widths by
        # only modestly increasing the digit width and keeping gaps fixed.
        # Base geometry for stroke=1: DIGIT_W=8, NORMAL_GAP=7, UNIT_GAP=4.
        base_digit_w = 8
        NORMAL_GAP = 7  # fixed gap between digit groups
        UNIT_GAP = 4    # fixed gap within HH, MM, SS

        # For thicker strokes, we slightly increase logical width but not
        # full (stroke-1)*2, so the total layout width stays close to 1px.
        # stroke=1 -> +0, stroke=2 -> +1, stroke=3 -> +2
        extra_w = max(0, stroke - 1)
        DIGIT_W = base_digit_w + extra_w

        # Vertically, anchor the baseline inside TIME_AREA. The MorphingClock
        # segments are defined relative to "y" as a baseline, so we choose the
        # bottom of the TIME band for maximum room.
        # For stroke=3, shift baseline up 1px to prevent bottom segment (D)
        # from extending below TIME_AREA due to _px stroke expansion.
        baseline_shift = stroke // 3  # stroke=3→1, others→0
        y = TIME_AREA.y1 - baseline_shift

        # Calculate total width with conditional gaps
        # Gaps between digits: S1-S10, S10-M1, M1-M10, M10-H1, H1-H10
        # S1-S10: UNIT_GAP, S10-M1: NORMAL_GAP, M1-M10: UNIT_GAP, M10-H1: NORMAL_GAP, H1-H10: UNIT_GAP
        gaps = [UNIT_GAP, NORMAL_GAP, UNIT_GAP, NORMAL_GAP, UNIT_GAP]
        total_width = 6 * DIGIT_W + sum(gaps)
        # Center horizontally within TIME_AREA instead of full display width
        start_x = TIME_AREA.x0 + (TIME_AREA.width - total_width) // 2

        # Start from the rightmost digit (seconds ones)
        x = start_x + total_width - DIGIT_W

        self.digits = []
        for i in range(6):
            self.digits.append(
                Digit(None, 0, x, y, None, stroke=stroke)
            )
            if i < 5:
                x -= DIGIT_W + gaps[i]

        # === Colon placement (EXACT) ===
        y_center = y - (segH + 1)

        # HH:MM
        h1_right = self.digits[4].x + DIGIT_W
        self.colon1 = Colon(
            None,
            x=h1_right + (NORMAL_GAP - stroke) // 2,
            y_center=y_center,
            color=None,
            stroke=stroke,
        )

        # MM:SS
        m1_right = self.digits[2].x + DIGIT_W
        self.colon2 = Colon(
            None,
            x=m1_right + (NORMAL_GAP - stroke) // 2,
            y_center=y_center,
            color=None,
            stroke=stroke,
        )

    def set_time(self, time_str, matrix, color):
        """Set the time for the morphing digits (non-blocking)."""
        digits = [c for c in time_str if c.isdigit()]
        if len(digits) == 6:
            h10, h1, m10, m1, s10, s1 = digits
            mapped = [s1, s10, m1, m10, h1, h10]

            for digit, char in zip(self.digits, mapped):
                digit.m = matrix
                digit.color = color
                val = int(char)
                if val != digit.Value() and not digit.is_morphing():
                    # Brief white flash of target digit — non-blocking, persists in frame buffer
                    if self.flash_enabled:
                        for s in DIGIT_SEGMENTS[val]:
                            digit._seg(s, self.flash_color)
                    # Start the morph animation (step-based, no sleep)
                    digit.Morph(val)

    def update(self):
        """Advance all active morphs by one step (called each frame)."""
        for digit in self.digits:
            digit.morph_tick()

    def draw(self, matrix, color):
        """Draw the morphing digits and colons.

        Non-morphing digits are drawn via ``digit.Draw()``.
        Morphing digits are NOT drawn here — the step-based morph
        functions (``_step_morph_to_X``) handle all their pixel drawing
        one frame at a time. Calling ``digit.Draw()`` on a morphing digit
        would overwrite the morph progress with the old digit value.
        """
        for digit in self.digits:
            if not digit.is_morphing():
                digit.Draw()

        # Draw colons
        self.colon1.matrix = matrix
        self.colon1.color = color
        self.colon2.matrix = matrix
        self.colon2.color = color
        self.colon1.draw()
        self.colon2.draw()

    def set_stroke_width(self, width):
        """Update the stroke width and recompute digit layout."""
        self.stroke_width = max(1, min(3, width))
        self._create_digits()

    def set_anim_speed(self, speed: float):
        """Update the animation frame delay for morphing."""
        self.anim_speed = max(0.001, min(0.1, speed))
        for digit in self.digits:
            digit.anim = self.anim_speed

    def set_flash_enabled(self, enabled: bool):
        """Enable or disable the brief white flash at morph start."""
        self.flash_enabled = enabled

    def set_flash_color(self, color):
        """Set the flash color used at morph start."""
        self.flash_color = color

    def opening_animation(self, matrix, color):
        """Startup animation: morph all digits from 00:00:00 to current time."""
        from datetime import datetime
        from .formatters import format_time

        # Attach matrix/color and reset all digits to 0
        for digit in self.digits:
            digit.m = matrix
            digit.color = color
            digit.clear_digit_area()
            digit.draw_static_digit(0)

        # Get current time as HHMMSS digits
        now = datetime.now()
        time_str = format_time(now, show_seconds=True, use_24h=True)
        digits = [c for c in time_str if c.isdigit()]
        if len(digits) != 6:
            return

        h10, h1, m10, m1, s10, s1 = digits
        target_values = [int(h10), int(h1), int(m10), int(m1), int(s10), int(s1)]

        # self.digits is ordered from rightmost (S1) to leftmost (H10).
        digit_indices = [5, 4, 3, 2, 1, 0]  # H10, H1, M10, M1, S10, S1

        currents = [0] * 6

        # Save flash_enabled state, disable it for opening sweep
        saved_flash = self.flash_enabled
        self.flash_enabled = False

        # Step all digits up together until each reaches its target
        while True:
            any_step = False
            for i in range(6):
                target = target_values[i]
                if currents[i] < target:
                    currents[i] += 1
                    d = self.digits[digit_indices[i]]
                    d.Morph(currents[i])
                    any_step = True
            if not any_step:
                break
            # In opening animation, run full morphs (blocking is OK here)
            # since nothing else needs updating during startup
            while any(d.is_morphing() for d in self.digits):
                for d in self.digits:
                    d.morph_tick()
                time.sleep(self.anim_speed)

        # Restore flash setting
        self.flash_enabled = saved_flash

        # Final cleanup to ensure exact target masks
        for i in range(6):
            target = target_values[i]
            d = self.digits[digit_indices[i]]
            d.draw_static_digit(target)

        # Small pause before handing over to normal rendering
        time.sleep(0.15)


class Colon:
    """Draws two dots for colons between HH:MM:SS."""

    def __init__(self, matrix, x, y_center, color, stroke=1):
        self.matrix = matrix
        self.x = x
        self.yc = y_center
        self.color = color
        self.stroke = max(1, stroke)

    def draw_dot(self, x, y):
        """Draw a single dot with stroke width support."""
        half = self.stroke // 2
        for dx in range(-half, self.stroke - half):
            for dy in range(-half, self.stroke - half):
                self.matrix.SetPixel(
                    x + dx,
                    y + dy,
                    self.color.red,
                    self.color.green,
                    self.color.blue,
                )

    def draw(self):
        """Draw the two dots for the colon."""
        # EXACT MorphingClockQ vertical alignment
        top = self.yc + (segH // 2)
        bottom = self.yc - (segH // 2)

        self.draw_dot(self.x, top)
        self.draw_dot(self.x, bottom)


# ----------------------------
# Digit (EXACT behavior)
# ----------------------------
class Digit:
    def __init__(self, matrix, value, x, y, color, stroke=1, anim_speed=0.005):
        self.m = matrix
        self.v = value
        self.x = x
        self.y = y
        self.color = color
        self.stroke_width = max(1, stroke)
        self.anim = anim_speed
        self.black = graphics.Color(0, 0, 0)
        # Step-based morph state
        self._morph = None  # {'target': int, 'step': int, 'max_step': int}

    def is_morphing(self):
        """Return True if this digit is currently animating a morph."""
        return self._morph is not None

    def _stroke_offsets(self):
        """Generate stroke offsets for segment drawing."""
        w = self.stroke_width
        half = w // 2
        if w % 2 == 1:
            return range(-half, half + 1)
        else:
            return range(-half, half)

    def _sweep_step(self):
        """Return sweep step size based on stroke width.

        stroke=1 → step=1 (crisp, 1px steps)
        stroke=2 → step=1 (same as before, clean)
        stroke=3 → step=2 (avoids heavy overlap of 3px blocks stepping 1px)
        """
        return max(1, self.stroke_width - 1)

    def _raw_px(self, x, y, c):
        """Draw a single raw pixel (NO stroke expansion).
        Wrapped in try/except to avoid SetPixel errors at the display edges.
        """
        try:
            self.m.SetPixel(
                self.x + x,
                self.y - y,
                c.red,
                c.green,
                c.blue,
            )
        except Exception:
            pass

    def clear_digit_area(self):
        """
        Clear the entire digit area using RAW pixels,
        sized to cover the maximum stroke footprint on both sides.
        """
        min_x = -MAX_STROKE
        max_x = segW + 2 + MAX_STROKE
        min_y = -MAX_STROKE
        max_y = segH * 2 + 2 + MAX_STROKE

        for px in range(min_x, max_x + 1):
            for py in range(min_y, max_y + 1):
                self._raw_px(px, py, self.black)

    # ----------------------------
    # Low-level drawing
    # ----------------------------
    def _px(self, x, y, c):
        """Draw a pixel with stroke width support."""
        h = self.stroke_width // 2
        for dx in range(-h, self.stroke_width - h):
            for dy in range(-h, self.stroke_width - h):
                self.m.SetPixel(
                    self.x + x + dx,
                    self.y - y + dy,
                    c.red, c.green, c.blue
                )

    def _line(self, x0, y0, x1, y1, c):
        """Draw a line with stroke width support."""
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

    # ----------------------------
    # Segment geometry (EXACT)
    # ----------------------------
    def _seg(self, s, c):
        if s == sA:
            self._line(1, segH*2+2, segW, segH*2+2, c)
        elif s == sB:
            self._line(segW+1, segH*2+1, segW+1, segH+2, c)
        elif s == sC:
            self._line(segW+1, 1, segW+1, segH, c)
        elif s == sD:
            self._line(1, 0, segW, 0, c)
        elif s == sE:
            self._line(0, 1, 0, segH, c)
        elif s == sF:
            self._line(0, segH*2+1, 0, segH+2, c)
        elif s == sG:
            self._line(1, segH+1, segW, segH+1, c)

    # ----------------------------
    # Public API (Arduino-like)
    # ----------------------------
    def Value(self):
        return self.v

    def SetColor(self, c):
        self.color = c

    def Draw(self, value=None):
        if value is None:
            value = self.v
        mask = digitBits[value]
        for i, s in enumerate([sA, sB, sC, sD, sE, sF, sG]):
            if mask & (1 << (7 - i)):
                self._seg(s, self.color)
        self.v = value

    def draw_static_digit(self, value):
        """Draw the final digit mask to clear any leftover pixels."""
        self.clear_digit_area()
        for s in DIGIT_SEGMENTS[value]:
            self._seg(s, self.color)
        self.v = value

    # ----------------------------
    # Morph dispatcher (STEP-BASED)
    # ----------------------------
    def Morph(self, new_value):
        """Start a step-based morph toward new_value. Non-blocking."""
        if new_value == self.v:
            return

        step_size = self._sweep_step()

        # Determine max position for this morph (endpoint, exclusive)
        if new_value == 0:
            max_pos = segW + 1
        elif new_value == 1:
            max_pos = segW + 2
        elif new_value == 2:
            max_pos = segW + 1
        elif new_value == 3:
            max_pos = segW + 1
        elif new_value == 4:
            max_pos = segW
        elif new_value == 5:
            max_pos = segW
        elif new_value == 6:
            max_pos = segW + 1
        elif new_value == 7:
            max_pos = segW + 2
        elif new_value == 8:
            max_pos = segW + 1
        elif new_value == 9:
            max_pos = segW + 2
        else:
            max_pos = 1

        self._morph = {
            'target': new_value,
            'step': -1,  # -1 = flash was shown, wait 1 frame before morph starts
            'max_pos': max_pos,
            'step_size': step_size,
        }

    def morph_tick(self):
        """Execute one step of the current morph. Called each frame.

        The position advances by ``step_size`` each tick (step_size=1 for
        stroke 1/2, step_size=2 for stroke 3) so the sweep speed stays
        consistent across stroke widths.

        Returns True if morphing is still active, False when done.
        """
        if self._morph is None:
            return False

        m = self._morph

        # Step -1: flash was shown last frame — advance to position 0 this frame
        if m['step'] == -1:
            m['step'] = 0
            if m['step'] >= m['max_pos']:
                self._finish_morph()
                return False
            return True

        i = m['step']
        target = m['target']

        # Dispatch to the right step function
        if target == 0:
            self._step_morph_to_0(i)
        elif target == 1:
            self._step_morph_to_1(i)
        elif target == 2:
            self._step_morph_to_2(i)
        elif target == 3:
            self._step_morph_to_3(i)
        elif target == 4:
            self._step_morph_to_4(i)
        elif target == 5:
            self._step_morph_to_5(i)
        elif target == 6:
            self._step_morph_to_6(i)
        elif target == 7:
            self._step_morph_to_7(i)
        elif target == 8:
            self._step_morph_to_8(i)
        elif target == 9:
            self._step_morph_to_9(i)

        m['step'] += m['step_size']
        if m['step'] >= m['max_pos']:
            self._finish_morph()
            return False

        return True

    def _finish_morph(self):
        """Clean up after morph completes."""
        self.draw_static_digit(self._morph['target'])
        self._morph = None

    # ----------------------------
    # Generic fallback (rarely used)
    # ----------------------------
    def _generic_morph(self, nv):
        old = digitBits[self.v]
        new = digitBits[nv]
        for i, s in enumerate([sA, sB, sC, sD, sE, sF, sG]):
            bit = 1 << (7 - i)
            if old & bit and not new & bit:
                self._seg(s, self.black)
        time.sleep(self.anim)
        for i, s in enumerate([sA, sB, sC, sD, sE, sF, sG]):
            bit = 1 << (7 - i)
            if new & bit:
                self._seg(s, self.color)

    # ============================================================
    # STEP-BASED MORPH FUNCTIONS (one iteration per tick)
    # ============================================================
    # Each _step_morph_to_X(i) executes the body of the original
    # loop for iteration i — one sweep position per frame.

    def _step_morph_to_1(self, i):
        half = self.stroke_width // 2
        for b in range(-half, half + 1):
            self._line(i-1+b, 1, i-1+b, segH, self.black)
            self._line(i+b,   1, i+b,   segH, self.color)
            self._line(i-1+b, segH*2+1, i-1+b, segH+2, self.black)
            self._line(i+b,   segH*2+1, i+b,   segH+2, self.color)
            self._px(i+b, segH*2+2, self.black)
            self._px(i+b, 0, self.black)
            self._px(i+b, segH+1, self.black)

    def _step_morph_to_2(self, i):
        half = self.stroke_width // 2
        for b in range(-half, half + 1):
            self._px(segW - i + b, segH*2+2, self.color)
            self._px(segW - i + b, segH+1, self.color)
            self._px(segW - i + b, 0, self.color)
            self._line(segW+1-i+b, 1, segW+1-i+b, segH, self.black)
            self._line(segW-i+b, 1, segW-i+b, segH, self.color)

    def _step_morph_to_3(self, i):
        half = self.stroke_width // 2
        for b in range(-half, half + 1):
            self._line(i+b,   1, i+b,   segH, self.black)
            self._line(i+1+b, 1, i+1+b, segH, self.color)

    def _step_morph_to_4(self, i):
        half = self.stroke_width // 2
        for b in range(-half, half + 1):
            self._px(segW - i + b, segH * 2 + 2, self.black)  # erase A
            self._px(0, segH * 2 + 1 - i + b, self.color)  # draw F
            self._px(1 + i + b, 0, self.black)  # erase D

    def _step_morph_to_5(self, i):
        half = self.stroke_width // 2
        for b in range(-half, half + 1):
            self._px(segW + 1, segH + 2 + i + b, self.black)  # erase B
            self._px(segW - i + b, segH * 2 + 2, self.color)  # draw A
            self._px(segW - i + b, 0, self.color)  # draw D

    def _step_morph_to_6(self, i):
        half = self.stroke_width // 2
        for b in range(-half, half + 1):
            self._line(segW - i + b, 1, segW - i + b, segH, self.color)
            if i > 0:
                self._line(segW - i + 1 + b, 1, segW - i + 1 + b, segH, self.black)

    def _step_morph_to_7(self, i):
        half = self.stroke_width // 2
        for b in range(-half, half + 1):
            # Move E left → right
            self._line(i - 1 + b, 1, i - 1 + b, segH, self.black)
            self._line(i + b, 1, i + b, segH, self.color)
            # Move F left → right
            self._line(i - 1 + b, segH * 2 + 1, i - 1 + b, segH + 2, self.black)
            self._line(i + b, segH * 2 + 1, i + b, segH + 2, self.color)
            # Gradually erase D and G
            self._px(1 + i + b, 0, self.black)              # D
            self._px(1 + i + b, segH + 1, self.black)       # G

    def _step_morph_to_8(self, i):
        half = self.stroke_width // 2
        for b in range(-half, half + 1):
            # Move B right → left
            self._line(segW - i + b, segH * 2 + 1, segW - i + b, segH + 2, self.color)
            if i > 0:
                self._line(segW - i + 1 + b, segH * 2 + 1, segW - i + 1 + b, segH + 2, self.black)
            # Move C right → left
            self._line(segW - i + b, 1, segW - i + b, segH, self.color)
            if i > 0:
                self._line(segW - i + 1 + b, 1, segW - i + 1 + b, segH, self.black)
            # Gradually draw D and G
            if i < segW:
                self._px(segW - i + b, 0, self.color)              # D
                self._px(segW - i + b, segH + 1, self.color)        # G

    def _step_morph_to_9(self, i):
        half = self.stroke_width // 2
        for b in range(-half, half + 1):
            # Move E left → right
            self._line(i - 1 + b, 1, i - 1 + b, segH, self.black)
            self._line(i + b, 1, i + b, segH, self.color)

    def _step_morph_to_0(self, i):
        half = self.stroke_width // 2
        # morph_to_0 checks self.v (old value) to decide which transition to use
        if self.v == 1:
            for b in range(-half, half + 1):
                # slide B → F
                self._line(segW - i + b, segH * 2 + 1, segW - i + b, segH + 2, self.color)
                if i > 0:
                    self._line(segW - i + 1 + b, segH * 2 + 1, segW - i + 1 + b, segH + 2, self.black)
                # slide E → C
                self._line(segW - i + b, 1, segW - i + b, segH, self.color)
                if i > 0:
                    self._line(segW - i + 1 + b, 1, segW - i + 1 + b, segH, self.black)
                if i < segW:
                    self._px(segW - i + b, segH * 2 + 2, self.color)  # A
                    self._px(segW - i + b, 0, self.color)              # D

        if self.v == 2:
            for b in range(-half, half + 1):
                # slide B → F
                self._line(segW - i + b, segH * 2 + 1, segW - i + b, segH + 2, self.color)
                if i > 0:
                    self._line(segW - i + 1 + b, segH * 2 + 1, segW - i + 1 + b, segH + 2, self.black)
                self._px(1 + i + b, segH + 1, self.black)  # erase G
                if i < segW:
                    self._px(segW + 1, segH + 1 - i + b, self.color)  # draw C

        if self.v == 3:
            for b in range(-half, half + 1):
                # slide B → F
                self._line(segW - i + b, segH * 2 + 1, segW - i + b, segH + 2, self.color)
                if i > 0:
                    self._line(segW - i + 1 + b, segH * 2 + 1, segW - i + 1 + b, segH + 2, self.black)
                # C → E
                self._line(segW - i + b, 1, segW - i + b, segH, self.color)
                if i > 0:
                    self._line(segW - i + 1 + b, 1, segW - i + 1 + b, segH, self.black)
                self._px(segW - i + b, segH + 1, self.black)  # erase G

        if self.v == 5:
            if i < segW:
                for b in range(-half, half + 1):
                    if i > 0:
                        self._line(1 + i + b, segH * 2 + 1, 1 + i + b, segH + 2, self.black)
                    self._line(2 + i + b, segH * 2 + 1, 2 + i + b, segH + 2, self.color)

        if self.v in (5, 9):
            if i < segW:
                for b in range(-half, half + 1):
                    self._px(segW - i + b, segH + 1, self.black)
                    self._px(0, segH - i + b, self.color)
