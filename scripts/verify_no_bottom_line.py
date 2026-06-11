"""
Pixel-level proof: verify _redraw_common_segments does NOT create y=0 pixels
for the 0→1 morph at stroke=2.

We simulate a virtual pixel buffer and trace every SetPixel call from
_redraw_common_segments, then assert the y=0 row is completely clean.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# Mock the RGB matrix module
import types
import json

class MockMatrix:
    """Records every SetPixel call for analysis."""
    def __init__(self):
        self.pixels = {}  # (x, y) -> (r, g, b)
    
    def SetPixel(self, x, y, r, g, b):
        self.pixels[(x, y)] = (r, g, b)
    
    def get_pixels_at(self, y):
        """Return all x positions with non-black pixels at given y."""
        return {x for (x, py), (r, g, b) in self.pixels.items()
                if py == y and (r, g, b) != (0, 0, 0)}

# Mock the rgbmatrix module
rgbmatrix = types.ModuleType('rgbmatrix')
class GraphicsColor:
    def __init__(self, r, g, b):
        self.red = r
        self.green = g
        self.blue = b
class Graphics:
    Color = GraphicsColor
setattr(rgbmatrix, 'graphics', type('g', (), {'Color': GraphicsColor})())

# Replace the import
sys.modules['rgbmatrix'] = rgbmatrix
sys.modules['rgbmatrix.graphics'] = rgbmatrix.graphics

# Now import the module
from ledclock.features.time_display.morphing_clock import Digit, segH, segW, sA, sB, sC, sD, sE, sF, sG, DIGIT_SEGMENTS, MAX_STROKE

def simulate_redraw(old_val, target, stroke_width, color=(0, 255, 0)):
    """Simulate _redraw_common_segments and return matrix + any y=0 pixels."""
    matrix = MockMatrix()
    c = GraphicsColor(*color)
    
    digit = Digit(matrix, old_val, 0, 20, c, stroke=stroke_width)
    # Draw the old digit first (simulate initial state)
    for s in DIGIT_SEGMENTS[old_val]:
        digit._seg(s, c)
    
    # Now simulate what morph_tick does:
    # Step function draws sweep (morph1 for target=1)
    # Then _redraw_common_segments runs
    
    # We're testing _redraw_common_segments specifically
    digit._redraw_common_segments(old_val, target)
    
    y0_pixels = matrix.get_pixels_at(20)  # y=20 is digit y=0 (self.y=20 → self.y-0=20)
    
    return matrix, y0_pixels

def test_transition(old_val, target, stroke, name):
    """Run simulation and assert no y=0 pixels."""
    matrix, y0 = simulate_redraw(old_val, target, stroke)
    all_pixels = matrix.pixels
    
    # Count non-black pixels at y=0 (matrix y = digit.y - 0 = digit.y)
    y0_nonblack = {(x, y) for (x, y), (r, g, b) in all_pixels.items()
                   if y == 20 and (r, g, b) != (0, 0, 0)}
    
    # Count all non-black pixels
    total_nonblack = len([v for v in all_pixels.values() if v != (0, 0, 0)])
    
    print(f"{name} (stroke={stroke}): y=0 non-black pixels: {len(y0_nonblack)}")
    if y0_nonblack:
        print(f"  BUG: Pixels at y=0: {sorted(y0_nonblack)}")
        return False
    else:
        print(f"  PASS: y=0 row is clean")
        return True

print("=" * 60)
print("VERIFICATION: _redraw_common_segments y=0 row check")
print("=" * 60)
print()

all_pass = True

# Test: 0→1 at stroke=2 (the main complaint)
all_pass &= test_transition(0, 1, 2, "0→1")

# Test: 6→7 at stroke=2 (the second complaint)
all_pass &= test_transition(6, 7, 2, "6→7")

# Test: various other transitions with D/G not in target
all_pass &= test_transition(0, 7, 2, "0→7")
all_pass &= test_transition(8, 1, 2, "8→1")
all_pass &= test_transition(3, 1, 2, "3→1")

# Test: transitions where D IS in target (should still work normally)
all_pass &= test_transition(0, 8, 2, "0→8")
all_pass &= test_transition(1, 0, 2, "1→0")

# Test: stroke=3
all_pass &= test_transition(0, 1, 3, "0→1")

print()
if all_pass:
    print("ALL TESTS PASSED: y=0 row is clean in every transition")
else:
    print("SOME TESTS FAILED: y=0 row has unexpected pixels")
    sys.exit(1)
