import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:smart_counter_web/api_client.dart';
import 'package:smart_counter_web/line_geometry.dart';
import 'package:smart_counter_web/models.dart';

/// An ApiClient whose "server" is [handler] (no network).
ApiClient fakeApi(Future<http.Response> Function(http.Request) handler) =>
    ApiClient(client: MockClient(handler), baseUrl: 'http://api.test');

http.Response jsonResponse(Object body, int status) => http.Response(
  jsonEncode(body),
  status,
  headers: {'content-type': 'application/json'},
);

void main() {
  group('uploadVideo', () {
    test(
      'sends multipart field "file" with the name, 201 -> VideoInfo',
      () async {
        late http.Request seen;
        final api = fakeApi((request) async {
          seen = request;
          return jsonResponse({
            'video_id': 'v1',
            'width': 1280,
            'height': 720,
            'fps': 60.0,
          }, 201);
        });

        final info = await api.uploadVideo(
          'clip.mp4',
          Uint8List.fromList([1, 2, 3]),
        );

        expect(seen.method, 'POST');
        expect(seen.url.toString(), 'http://api.test/videos');
        expect(seen.headers['content-type'], startsWith('multipart/form-data'));
        final body = latin1.decode(seen.bodyBytes);
        expect(body, contains('name="file"; filename="clip.mp4"'));
        expect(info.videoId, 'v1');
        expect(info.width, 1280);
      },
    );

    test('200 instead of 201 is not accepted', () async {
      final api = fakeApi(
        (_) async => jsonResponse({
          'video_id': 'v1',
          'width': 1,
          'height': 1,
          'fps': 1,
        }, 200),
      );
      expect(
        api.uploadVideo('a.mp4', Uint8List(1)),
        throwsA(isA<ApiException>()),
      );
    });

    test('400 -> ApiException with the detail text', () async {
      final api = fakeApi(
        (_) async =>
            jsonResponse({'detail': "'a.avi' is not an MP4 file"}, 400),
      );
      await expectLater(
        api.uploadVideo('a.avi', Uint8List(1)),
        throwsA(
          isA<ApiException>()
              .having((e) => e.statusCode, 'statusCode', 400)
              .having(
                (e) => e.message,
                'message',
                "Invalid input: 'a.avi' is not an MP4 file",
              ),
        ),
      );
    });
  });

  group('startJob', () {
    test('sends exactly the docs/02 body, 201 -> job id', () async {
      late http.Request seen;
      final api = fakeApi((request) async {
        seen = request;
        return jsonResponse({'job_id': 'j1'}, 201);
      });

      final jobId = await api.startJob(
        'v1',
        a: const VideoPoint(200, 560),
        b: const VideoPoint(1080, 560),
        classes: [2, 7],
        frameStep: 1,
        maxSeconds: 30,
      );

      expect(jobId, 'j1');
      expect(seen.url.toString(), 'http://api.test/videos/v1/jobs');
      expect(seen.headers['content-type'], startsWith('application/json'));
      expect(jsonDecode(seen.body), {
        'line': {
          'a': {'x': 200, 'y': 560},
          'b': {'x': 1080, 'y': 560},
        },
        'classes': [2, 7],
        'frame_step': 1,
        'max_seconds': 30.0,
      });
    });

    test('409 (a job is running) -> clear message', () async {
      final api = fakeApi(
        (_) async => jsonResponse({
          'detail': 'a job is already running: wait until it ends',
        }, 409),
      );
      await expectLater(
        api.startJob(
          'v1',
          a: const VideoPoint(0, 0),
          b: const VideoPoint(1, 1),
          classes: [2],
          frameStep: 1,
          maxSeconds: 0,
        ),
        throwsA(
          isA<ApiException>().having(
            (e) => e.message,
            'message',
            'Not possible right now: a job is already running: wait until it ends',
          ),
        ),
      );
    });

    test('400 validation list -> joined message', () async {
      final api = fakeApi(
        (_) async => jsonResponse({
          'detail': [
            {
              'loc': ['body', 'frame_step'],
              'msg': 'Input should be a valid integer',
            },
          ],
        }, 400),
      );
      await expectLater(
        api.startJob(
          'v1',
          a: const VideoPoint(0, 0),
          b: const VideoPoint(1, 1),
          classes: [2],
          frameStep: 1,
          maxSeconds: 0,
        ),
        throwsA(
          isA<ApiException>().having(
            (e) => e.message,
            'message',
            'Invalid input: body.frame_step: Input should be a valid integer',
          ),
        ),
      );
    });
  });

  group('getJob', () {
    test('200 -> JobStatus', () async {
      final api = fakeApi((request) async {
        expect(request.url.toString(), 'http://api.test/jobs/j1');
        return jsonResponse({'status': 'running', 'progress': 0.25}, 200);
      });
      final status = await api.getJob('j1');
      expect(status.state, JobState.running);
      expect(status.progress, 0.25);
    });

    test('404 -> message says the API may have been restarted', () async {
      final api = fakeApi(
        (_) async => jsonResponse({'detail': "unknown job id 'j1'"}, 404),
      );
      await expectLater(
        api.getJob('j1'),
        throwsA(
          isA<ApiException>()
              .having((e) => e.statusCode, 'statusCode', 404)
              .having((e) => e.message, 'message', contains('restarted')),
        ),
      );
    });

    test('answer that is not JSON -> ApiException, not a crash', () async {
      final api = fakeApi((_) async => http.Response('<html></html>', 200));
      expect(api.getJob('j1'), throwsA(isA<ApiException>()));
    });
  });

  test('network error (API down or CORS) -> friendly message', () async {
    final api = fakeApi(
      (_) async => throw http.ClientException('XMLHttpRequest error.'),
    );
    await expectLater(
      api.getJob('j1'),
      throwsA(
        isA<ApiException>()
            .having((e) => e.statusCode, 'statusCode', isNull)
            .having(
              (e) => e.message,
              'message',
              contains('Cannot reach the API at http://api.test'),
            ),
      ),
    );
  });

  test('firstFrame returns the JPEG bytes', () async {
    final api = fakeApi((request) async {
      expect(request.url.path, '/videos/v1/first-frame');
      return http.Response.bytes(
        [0xFF, 0xD8, 0xFF],
        200,
        headers: {'content-type': 'image/jpeg'},
      );
    });
    expect(await api.firstFrame('v1'), [0xFF, 0xD8, 0xFF]);
  });

  test('video and CSV URLs', () {
    final api = fakeApi((_) async => http.Response('', 500));
    expect(api.videoUrl('j1').toString(), 'http://api.test/jobs/j1/video');
    expect(api.csvUrl('j1').toString(), 'http://api.test/jobs/j1/events.csv');
  });

  test('errorMessage for an unexpected code and a body without detail', () {
    expect(
      errorMessage(500, 'Internal Server Error'),
      'API error (HTTP 500): no details',
    );
  });
}
