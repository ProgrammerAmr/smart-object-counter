/// Pure helpers for the counting line: no widgets, no HTTP, easy to unit-test.
///
/// Two coordinate systems meet here:
/// - DISPLAY pixels (`Offset`, doubles): where the user tapped on the screen.
/// - VIDEO pixels (`VideoPoint`, whole numbers): what the API expects
///   (docs/02: line coordinates are in original video pixels).
/// Using two different types means the compiler stops us from sending a
/// display position to the API by mistake.
///
/// The first frame is shown with `BoxFit.contain`: it is scaled to fit the box
/// and keeps its aspect ratio, so empty bars appear on two sides. A tap must be
/// mapped with the scale AND the bar size (the offset), not a plain multiply.
library;

import 'dart:math' as math;
import 'dart:ui' show Offset, Rect, Size;

/// A point in original video pixels. Same meaning as the core's `Point`.
class VideoPoint {
  const VideoPoint(this.x, this.y);

  final int x;
  final int y;

  @override
  bool operator ==(Object other) =>
      other is VideoPoint && other.x == x && other.y == y;

  @override
  int get hashCode => Object.hash(x, y);

  @override
  String toString() => '($x, $y)';
}

/// The rectangle (inside [box]) where a [video]-sized image is drawn by
/// `BoxFit.contain`, centred. Everything in [box] outside it is an empty bar.
///
/// Example: video 1280 x 720 in a box 800 x 600:
/// scale = min(800/1280, 600/720) = 0.625 -> shown 800 x 450,
/// offset = ((800-800)/2, (600-450)/2) = (0, 75): bars of 75 px top and bottom.
Rect containRect(Size box, Size video) {
  if (video.width <= 0 || video.height <= 0 || box.isEmpty) return Rect.zero;
  final scale = math.min(box.width / video.width, box.height / video.height);
  final shownW = video.width * scale;
  final shownH = video.height * scale;
  return Rect.fromLTWH(
    (box.width - shownW) / 2,
    (box.height - shownH) / 2,
    shownW,
    shownH,
  );
}

/// Map a tap in DISPLAY pixels (relative to the box's top-left corner) to
/// VIDEO pixels. Returns null when the tap is on an empty bar (or the box has
/// no size yet): such taps are ignored.
///
/// The result is rounded to whole pixels and clamped to [0, width] x
/// [0, height] (edges included, same rule as the core's check_line and the
/// Streamlit app's display_to_video): a tap on the very last shown pixel can
/// scale to just past the edge.
VideoPoint? displayToVideo(Offset tap, Size box, Size video) {
  final shown = containRect(box, video);
  if (shown.isEmpty) return null;
  // Rect.contains() leaves out the right and bottom edges; we keep them.
  final inside =
      tap.dx >= shown.left &&
      tap.dx <= shown.right &&
      tap.dy >= shown.top &&
      tap.dy <= shown.bottom;
  if (!inside) return null; // on a bar
  final scale = shown.width / video.width;
  final x = ((tap.dx - shown.left) / scale).round();
  final y = ((tap.dy - shown.top) / scale).round();
  return VideoPoint(
    x.clamp(0, video.width.round()),
    y.clamp(0, video.height.round()),
  );
}

/// The opposite direction, used to DRAW the line: VIDEO pixels -> DISPLAY
/// pixels inside the box (offset + point * scale).
Offset videoToDisplay(VideoPoint point, Size box, Size video) {
  final shown = containRect(box, video);
  if (shown.isEmpty) return shown.topLeft;
  final scale = shown.width / video.width;
  return Offset(shown.left + point.x * scale, shown.top + point.y * scale);
}

/// The A->B direction arrow, the same rule as the core's
/// `annotate.direction_arrow` (docs/05): it sits at the middle of the line,
/// at a right angle to it, and points from side "+" to side "-", where
/// side "+" is the direction of the normal (-dy, dx). A vehicle that crosses
/// the line the way the arrow points is counted as A->B.
/// Works in display pixels too: BoxFit.contain scales x and y by the SAME
/// factor, so right angles and sides stay the same. Returns (start, end), or
/// null for a zero-length line.
(Offset, Offset)? directionArrow(Offset a, Offset b, {double length = 40}) {
  final d = b - a;
  if (d.distance == 0) return null;
  final normal = Offset(-d.dy, d.dx) / d.distance; // unit normal towards side +
  final middle = (a + b) / 2;
  final half = normal * (length / 2);
  return (middle + half, middle - half);
}

/// The line the app starts with: horizontal, in the middle of the lower
/// third, from 15 % to 85 % of the width. Same rule as the Streamlit app's
/// `ui_helpers.default_line` (equal results for common sizes like 1280 x 720
/// and 1920 x 1080; Dart rounds .5 up, Python to even, so a few odd sizes can
/// differ by 1 px, which does not matter for a starting suggestion).
(VideoPoint, VideoPoint) defaultLine(int width, int height) {
  final y = (height * 5 / 6).round();
  return (
    VideoPoint((width * 0.15).round(), y),
    VideoPoint((width * 0.85).round(), y),
  );
}

/// Two-tap line drawing: 1st tap = A, 2nd tap = B, a 3rd tap starts a new
/// line at A. [taps] holds the taps of the current line (0, 1 or 2 points).
/// Same rule as the Streamlit app's `add_click`.
List<VideoPoint> addTap(List<VideoPoint> taps, VideoPoint point) {
  if (taps.length == 1) return [taps[0], point];
  return [point];
}

/// The result of reading the 4 number fields (A x, A y, B x, B y).
/// Either [a] and [b] are set (a usable line), or [error] explains why not.
class LineInput {
  const LineInput.ok(VideoPoint this.a, VideoPoint this.b) : error = null;
  const LineInput.invalid(String this.error) : a = null, b = null;

  final VideoPoint? a;
  final VideoPoint? b;
  final String? error;

  bool get isValid => error == null;
}

/// A light check of the 4 fields, so Start can be disabled with a clear reason
/// (owner decision for M9). It is form validation, not counting logic: the
/// API checks the line again (core check_line) and its 400 is the final word.
/// Rules: whole numbers, inside [0, width] x [0, height], A != B.
LineInput parseLineInputs(
  String ax,
  String ay,
  String bx,
  String by,
  int width,
  int height,
) {
  final fields = {'A x': ax, 'A y': ay, 'B x': bx, 'B y': by};
  final values = <int>[];
  for (final MapEntry(key: name, value: text) in fields.entries) {
    final value = int.tryParse(text.trim());
    if (value == null) return LineInput.invalid('$name must be a whole number');
    values.add(value);
  }
  final a = VideoPoint(values[0], values[1]);
  final b = VideoPoint(values[2], values[3]);
  for (final (name, p) in [('A', a), ('B', b)]) {
    if (p.x < 0 || p.x > width || p.y < 0 || p.y > height) {
      return LineInput.invalid(
        'point $name=$p is outside the frame (0..$width x 0..$height)',
      );
    }
  }
  if (a == b) {
    return const LineInput.invalid(
      'line has zero length (A == B): choose two different points',
    );
  }
  return LineInput.ok(a, b);
}
