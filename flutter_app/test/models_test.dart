import 'package:flutter_test/flutter_test.dart';
import 'package:smart_counter_web/models.dart';

void main() {
  test('class table = the API VEHICLE_CLASSES', () {
    expect(classNames.keys, [2, 3, 5, 7]);
  });

  test('VideoInfo.fromJson (whole fps number is fine too)', () {
    final v = VideoInfo.fromJson({
      'video_id': 'abc',
      'width': 1280,
      'height': 720,
      'fps': 60,
    });
    expect(v.videoId, 'abc');
    expect((v.width, v.height, v.fps), (1280, 720, 60.0));
  });

  group('JobStatus.fromJson', () {
    test('running: no counts, no error', () {
      final s = JobStatus.fromJson({'status': 'running', 'progress': 0.42});
      expect(s.state, JobState.running);
      expect(s.progress, 0.42);
      expect(s.counts, isNull);
      expect(s.error, isNull);
    });

    test('completed with counts', () {
      final s = JobStatus.fromJson({
        'status': 'completed',
        'progress': 1,
        'counts': {
          'by_direction': {'A->B': 0, 'B->A': 25},
          'by_class': {
            'car': {'A->B': 0, 'B->A': 24},
            'truck': {'A->B': 0, 'B->A': 1},
          },
          'total': 25,
        },
      });
      expect(s.state, JobState.completed);
      expect(s.progress, 1.0);
      expect(s.counts!.aToB, 0);
      expect(s.counts!.bToA, 25);
      expect(s.counts!.total, 25);
      expect(s.counts!.byClass['truck'], {'A->B': 0, 'B->A': 1});
    });

    test('completed with nothing counted: empty by_class', () {
      final s = JobStatus.fromJson({
        'status': 'completed',
        'progress': 1.0,
        'counts': {
          'by_direction': {'A->B': 0, 'B->A': 0},
          'by_class': <String, dynamic>{},
          'total': 0,
        },
      });
      expect(s.counts!.byClass, isEmpty);
    });

    test('failed with error', () {
      final s = JobStatus.fromJson({
        'status': 'failed',
        'progress': 0.1,
        'error': 'RuntimeError: boom',
      });
      expect(s.state, JobState.failed);
      expect(s.error, 'RuntimeError: boom');
      expect(s.counts, isNull);
    });

    test(
      'counts sent while running are ignored (final only when completed)',
      () {
        final s = JobStatus.fromJson({
          'status': 'running',
          'progress': 0.5,
          'counts': {'by_direction': {}, 'by_class': {}, 'total': 3},
        });
        expect(s.counts, isNull);
      },
    );

    test('unknown status -> FormatException', () {
      expect(
        () => JobStatus.fromJson({'status': 'paused', 'progress': 0}),
        throwsFormatException,
      );
    });
  });

  group('errorDetail', () {
    test('string detail (HTTPException)', () {
      expect(
        errorDetail('{"detail": "unknown video id \'x\'"}'),
        "unknown video id 'x'",
      );
    });

    test('list detail (422 -> 400 validation errors)', () {
      const body =
          '{"detail": [{"type": "int_parsing", '
          '"loc": ["body", "frame_step"], "msg": "Input should be a valid integer", '
          '"input": "abc"}, {"loc": ["body", "line"], "msg": "Field required"}]}';
      expect(
        errorDetail(body),
        'body.frame_step: Input should be a valid integer; body.line: Field required',
      );
    });

    test('not JSON, no detail, odd detail -> null', () {
      expect(errorDetail('<html>Bad gateway</html>'), isNull);
      expect(errorDetail('{"message": "x"}'), isNull);
      expect(errorDetail('[1, 2]'), isNull);
      expect(errorDetail('{"detail": 5}'), isNull);
    });
  });
}
