#!/usr/bin/env python3
"""
DEFINITIVE pixel-by-pixel trace of 0→1 morph at stroke=2.

For EACH step, lists exactly which pixels exist at y=0,
and determines whether each pixel is expected (old D being erased)
or a bug (persistent artifact).
"""

import sys
sys.path.insert(0, '.')

from scripts.simulate_all_transitions import (
    SimCanvas, SimDigit, SimColor, COLOR_ON, COLOR_BLACK,
    segH, segW, sA, sB, sC, sD, sE, sF, sG,
    DIGIT_SEGMENTS,
)

canvas = SimCanvas()
digit = SimDigit(canvas, 0, 0, 20, stroke=2)
digit.clear_digit_area()
digit.Draw(0)

print("=" * 72)
print("PIXEL TRACE: 0→1 at stroke=2")
print("=" * 72)
print()

# Show initial y=0 pixels
print("INITIAL STATE (digit 0 at stroke=2):")
init_y0 = sorted([(x, y) for (x, y), c in canvas.pixels.items()
                   if digit.y - y == 0 and 0 <= x - digit.x <= segW + 1])
for (x, y) in init_y0:
    local_x = x - digit.x
    print(f"  Pixel at screen=({x},{y})  local=({local_x},0)")
print()

digit.Morph(1)
max_steps = digit._max_steps(1)

for step in range(max_steps):
    digit.morph_tick()
    
    y0_pixels = sorted([(x, y) for (x, y), c in canvas.pixels.items()
                        if digit.y - y == 0 and 0 <= x - digit.x <= 9])
    
    if y0_pixels:
        print(f"Step {step+1}/{max_steps}: {len(y0_pixels)} y=0 pixel(s)")
        for (x, y) in y0_pixels:
            local_x = x - digit.x
            print(f"  screen=({x},{y})  local=({local_x},0)", end="")
            # Determine if this is expected old D or an artifact
            if 1 <= local_x <= 8:
                print(f"  ← OLD D segment (expected, being erased)")
            elif local_x == 0:
                print(f"  ← Sweep expansion at x=0 (from E→C sweep _px(0,1))")
            elif local_x == 9:
                print(f"  ← x=9 expansion (from C's border or sweep)")
            elif local_x == 10:
                print(f"  ← x=10 expansion (beyond digit)")
            else:
                print()
    else:
        print(f"Step {step+1}/{max_steps}: NO y=0 pixels (CLEAN)")

print()
print("=" * 72)
print("POST-MORPH STATE (after draw_static_digit(1)):")
post_y0 = sorted([(x, y) for (x, y), c in canvas.pixels.items()
                   if digit.y - y == 0 and 0 <= x - digit.x <= segW + 1])
if post_y0:
    for (x, y) in post_y0:
        local_x = x - digit.x
        print(f"  ARTIFACT at screen=({x},{y})  local=({local_x},0)")
else:
    print("  CLEAN — no y=0 pixels")
