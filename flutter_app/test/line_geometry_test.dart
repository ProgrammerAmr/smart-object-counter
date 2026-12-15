import 'dart:ui' show Offset, Rect, Size;

import 'package:flutter_test/flutter_test.dart';
import 'package:smart_counter_web/line_geometry.dart';

void main() {
  const video = Size(1280, 720);

  group('containRect', () {
    test('wide box: bars left and right', () {
      // scale = min(1600/1280, 600/720) = 0.8333 -> shown 1066.67 x 600
      final r = containRect(const Size(1600, 600), video);
      expect(r.top, 0);
      expect(r.height, closeTo(600, 1e-9));
      expect(r.width, closeTo(1066.667, 1e-3));
      expect(r.left, closeTo((1600 - 1066.667) / 2, 1e-3));
    });

    test('tall box: bars top and bottom (the plan example)', () {
      final r = containRect(const Size(800, 600), video);
      expect(r, const Rect.fromLTWH(0, 75, 800, 450));
    });

    test('exact fit: no bars', () {
      expect(
        containRect(const Size(640, 360), video),
        const Rect.fromLTWH(0, 0, 640, 360),
      );
    });

    test('empty box or video -> Rect.zero', () {
      expect(containRect(Size.zero, video), Rect.zero);
      expect(containRect(const Size(800, 600), Size.zero), Rect.zero);
    });
  });

  group('displayToVideo (box 800 x 600, bars of 75 px top and bottom)', () {
    const box = Size(800, 600);

    test('centre tap uses scale AND offset', () {
      // (400-0)/0.625 = 640, (300-75)/0.625 = 360
      expect(
        displayToVideo(const Offset(400, 300), box, video),
        const VideoPoint(640, 360),
      );
    });

    test('a plain multiply would be wrong by the offset', () {
      // Without the offset: 300 / 0.625 = 480, not 360.
      final p = displayToVideo(const Offset(400, 300), box, video)!;
      expect(p.y, isNot(480));
    });

    test('taps on the bars are ignored', () {
      expect(displayToVideo(const Offset(100, 50), box, video), isNull);
      expect(displayToVideo(const Offset(100, 74.9), box, video), isNull);
      expect(displayToVideo(const Offset(100, 525.1), box, video), isNull);
      expect(displayToVideo(const Offset(100, 599), box, video), isNull);
    });

    test('taps on the bars at the sides are ignored (wide box)', () {
      const wide = Size(1600, 600); // shown x from 266.67 to 1333.33
      expect(displayToVideo(const Offset(100, 300), wide, video), isNull);
      expect(displayToVideo(const Offset(1500, 300), wide, video), isNull);
      expect(
        displayToVideo(const Offset(800, 300), wide, video),
        const VideoPoint(640, 360),
      );
    });

    test('edges of the shown image are included', () {
      expect(
        displayToVideo(const Offset(0, 75), box, video),
        const VideoPoint(0, 0),
      );
      expect(
        displayToVideo(const Offset(800, 525), box, video),
        const VideoPoint(1280, 720),
      );
    });

    test('result is rounded to whole pixels', () {
      // 100.3 / 0.625 = 160.48 -> 160 ; (200.4-75)/0.625 = 200.64 -> 201
      expect(
        displayToVideo(const Offset(100.3, 200.4), box, video),
        const VideoPoint(160, 201),
      );
    });

    test('box without a size yet -> null', () {
      expect(displayToVideo(Offset.zero, Size.zero, video), isNull);
    });
  });

  group('videoToDisplay', () {
    test('inverse of the plan example', () {
      expect(
        videoToDisplay(const VideoPoint(640, 360), const Size(800, 600), video),
        const Offset(400, 300),
      );
    });

    test(
      'round trip display -> video -> display stays within half a pixel',
      () {
        const box = Size(1000, 700);
        for (final tap in const [
          Offset(10, 100),
          Offset(500, 350),
          Offset(990, 600),
        ]) {
          final v = displayToVideo(tap, box, video);
          expect(v, isNotNull, reason: 'tap $tap should be on the image');
          final back = videoToDisplay(v!, box, video);
          final scale = containRect(box, video).width / video.width;
          expect((back - tap).distance, lessThanOrEqualTo(0.71 * scale + 1e-9));
        }
      },
    );
  });

  group('directionArrow (values from the Python core direction_arrow)', () {
    void same(Offset a, Offset b, Offset start, Offset end) {
      final arrow = directionArrow(a, b)!;
      expect((arrow.$1 - start).distance, lessThan(1e-9));
      expect((arrow.$2 - end).distance, lessThan(1e-9));
    }

    test('horizontal line A left, B right: arrow points up', () {
      same(
        const Offset(0, 0),
        const Offset(10, 0),
        const Offset(5, 20),
        const Offset(5, -20),
      );
      same(
        const Offset(200, 560),
        const Offset(1080, 560),
        const Offset(640, 580),
        const Offset(640, 540),
      );
    });

    test('vertical and slanted lines', () {
      same(
        const Offset(100, 100),
        const Offset(100, 300),
        const Offset(80, 200),
        const Offset(120, 200),
      );
      same(
        const Offset(0, 0),
        const Offset(30, 40),
        const Offset(-1, 32),
        const Offset(31, 8),
      );
    });

    test('zero-length line -> null', () {
      expect(directionArrow(const Offset(3, 3), const Offset(3, 3)), isNull);
    });
  });

  group('defaultLine', () {
    test('same values as ui_helpers.default_line for 1280 x 720', () {
      expect(defaultLine(1280, 720), (
        const VideoPoint(192, 600),
        const VideoPoint(1088, 600),
      ));
    });

    test('same values as ui_helpers.default_line for 1920 x 1080', () {
      expect(defaultLine(1920, 1080), (
        const VideoPoint(288, 900),
        const VideoPoint(1632, 900),
      ));
    });
  });

  group('addTap', () {
    const p1 = VideoPoint(1, 1), p2 = VideoPoint(2, 2), p3 = VideoPoint(3, 3);

    test('1st tap = A, 2nd = B, 3rd starts a new line at A', () {
      var taps = <VideoPoint>[];
      taps = addTap(taps, p1);
      expect(taps, [p1]);
      taps = addTap(taps, p2);
      expect(taps, [p1, p2]);
      taps = addTap(taps, p3);
      expect(taps, [p3]);
    });
  });

  group('parseLineInputs (light check, the API checks again)', () {
    LineInput parse(String ax, String ay, String bx, String by) =>
        parseLineInputs(ax, ay, bx, by, 1280, 720);

    test('valid line', () {
      final r = parse('200', '560', '1080', ' 560 ');
      expect(r.isValid, isTrue);
      expect(r.a, const VideoPoint(200, 560));
      expect(r.b, const VideoPoint(1080, 560));
    });

    test('frame edges are allowed (same as core check_line)', () {
      expect(parse('0', '0', '1280', '720').isValid, isTrue);
    });

    test('not a whole number', () {
      expect(parse('', '1', '2', '3').error, 'A x must be a whole number');
      expect(parse('1', '2', '3.5', '4').error, 'B x must be a whole number');
      expect(parse('1', '2', '3', 'abc').error, 'B y must be a whole number');
    });

    test('outside the frame', () {
      expect(
        parse('1281', '0', '5', '5').error,
        'point A=(1281, 0) is outside the frame (0..1280 x 0..720)',
      );
      expect(parse('1', '1', '5', '-1').error, contains('point B=(5, -1)'));
    });

    test('zero length', () {
      expect(parse('5', '5', '5', '5').error, contains('zero length'));
    });
  });
}
