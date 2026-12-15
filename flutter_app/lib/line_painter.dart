/// Draws the counting line on top of the first frame: the segment, the A and
/// B labels, and the A->B direction arrow (same look and meaning as the
/// preview the core draws for the Streamlit app).
///
/// A CustomPainter gets a Canvas and draws with lines, circles and text.
/// The line is stored in VIDEO pixels; we convert to DISPLAY pixels with
/// videoToDisplay (scale + letterbox offset), so it sits on the right spot
/// whatever the window size.
library;

import 'package:material_ui/material_ui.dart';

import 'line_geometry.dart';

class LinePainter extends CustomPainter {
  const LinePainter({required this.a, required this.b, required this.video});

  /// Null when the 4 number fields do not make a valid line: nothing is drawn.
  final VideoPoint? a;
  final VideoPoint? b;

  /// Original video size in pixels.
  final Size video;

  static const _color = Color(0xFFFFEB3B); // yellow, visible on road scenes

  @override
  void paint(Canvas canvas, Size size) {
    if (a == null || b == null) return;
    final pa = videoToDisplay(a!, size, video);
    final pb = videoToDisplay(b!, size, video);
    final stroke = Paint()
      ..color = _color
      ..strokeWidth = 3
      ..strokeCap = StrokeCap.round;

    canvas.drawLine(pa, pb, stroke);
    canvas.drawCircle(pa, 5, Paint()..color = _color);
    canvas.drawCircle(pb, 5, Paint()..color = _color);
    _label(canvas, 'A', pa);
    _label(canvas, 'B', pb);

    final arrow = directionArrow(pa, pb);
    if (arrow != null) {
      final (start, end) = arrow;
      canvas.drawLine(start, end, stroke);
      // Arrow head: two short strokes back from the tip, at +-30 degrees.
      final back = (start - end) / (start - end).distance * 12;
      for (final angle in [0.5236, -0.5236]) {
        canvas.drawLine(end, end + _rotate(back, angle), stroke);
      }
    }
  }

  static Offset _rotate(Offset v, double radians) {
    final c = Offset.fromDirection(radians).dx; // cos
    final s = Offset.fromDirection(radians).dy; // sin
    return Offset(v.dx * c - v.dy * s, v.dx * s + v.dy * c);
  }

  static void _label(Canvas canvas, String text, Offset at) {
    final painter = TextPainter(
      text: TextSpan(
        text: text,
        style: const TextStyle(
          color: _color,
          fontSize: 20,
          fontWeight: FontWeight.bold,
          shadows: [Shadow(blurRadius: 3)],
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    painter.paint(canvas, at + const Offset(8, -26));
  }

  /// Redraw only when the line or the video size changed.
  @override
  bool shouldRepaint(LinePainter old) =>
      old.a != a || old.b != b || old.video != video;
}
