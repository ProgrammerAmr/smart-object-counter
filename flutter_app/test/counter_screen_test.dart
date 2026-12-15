import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:smart_counter_web/api_client.dart';
import 'package:smart_counter_web/counter_screen.dart';

/// A valid 1x1 PNG, so Image.memory has a real image to decode.
final onePixelPng = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==',
);

/// A fake API server: fixed answers for upload, first frame and start, and a
/// list of answers for GET /jobs/j1 (the last one repeats).
class FakeServer {
  FakeServer({required this.jobAnswers, this.uploadStatus = 201});

  final List<Map<String, dynamic>> jobAnswers;
  final int uploadStatus;
  Map<String, dynamic>? startBody;
  int jobGets = 0;

  ApiClient client() =>
      ApiClient(client: MockClient(_handle), baseUrl: 'http://api.test');

  Future<http.Response> _handle(http.Request request) async {
    final path = request.url.path;
    if (request.method == 'POST' && path == '/videos') {
      if (uploadStatus != 201) {
        return http.Response(
          jsonEncode({'detail': "'clip.mp4' is empty"}),
          uploadStatus,
        );
      }
      return http.Response(
        jsonEncode({
          'video_id': 'v1',
          'width': 1280,
          'height': 720,
          'fps': 60.0,
        }),
        201,
      );
    }
    if (path == '/videos/v1/first-frame') {
      return http.Response.bytes(onePixelPng, 200);
    }
    if (request.method == 'POST' && path == '/videos/v1/jobs') {
      startBody = jsonDecode(request.body) as Map<String, dynamic>;
      return http.Response(jsonEncode({'job_id': 'j1'}), 201);
    }
    if (path == '/jobs/j1') {
      final answer = jobAnswers[jobGets.clamp(0, jobAnswers.length - 1)];
      jobGets++;
      return http.Response(jsonEncode(answer), 200);
    }
    return http.Response(jsonEncode({'detail': 'no route $path'}), 404);
  }
}

const running = {'status': 'running', 'progress': 0.5};
const completed = {
  'status': 'completed',
  'progress': 1.0,
  'counts': {
    'by_direction': {'A->B': 0, 'B->A': 25},
    'by_class': {
      'car': {'A->B': 0, 'B->A': 25},
    },
    'total': 25,
  },
};

void main() {
  late List<Uri> opened;

  /// Pump the page with fakes in a 1000 x 2400 window. The frame box is then
  /// 868 x 450 (900 max width - 2 x 16 padding): the 1280 x 720 frame gets
  /// scale 0.625 -> 800 x 450, with empty bars of 34 px left and right.
  Future<void> showPage(WidgetTester tester, FakeServer server) async {
    tester.view.physicalSize = const Size(1000, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    opened = [];
    await tester.pumpWidget(
      MaterialApp(
        home: CounterScreen(
          api: server.client(),
          pickVideo: () async => PickedVideo('clip.mp4', Uint8List(3)),
          openUrl: opened.add,
          videoBuilder: (url) => Text('VIDEO $url'),
          pollInterval: const Duration(milliseconds: 10),
        ),
      ),
    );
  }

  Future<void> upload(WidgetTester tester) async {
    await tester.tap(find.text('Choose MP4...'));
    await tester.pump(); // picker + upload + first frame (fake: immediate)
    await tester.pump();
  }

  String field(WidgetTester tester, String label) => tester
      .widget<TextField>(find.byKey(Key('field-$label')))
      .controller!
      .text;

  /// Tap at [local] inside the frame box (its own pixels, bars included).
  Future<void> tapFrame(WidgetTester tester, Offset local) async {
    final topLeft = tester.getTopLeft(find.byKey(const Key('frame-box')));
    await tester.tapAt(topLeft + local);
    await tester.pump();
  }

  Finder startButton() => find.widgetWithText(FilledButton, 'Start');

  testWidgets('upload -> default line, taps -> A then B, bar tap ignored, '
      'start -> progress -> failed', (tester) async {
    final server = FakeServer(
      jobAnswers: [
        running,
        {'status': 'failed', 'progress': 0.5, 'error': 'RuntimeError: boom'},
      ],
    );
    await showPage(tester, server);
    await upload(tester);

    expect(find.text('clip.mp4: 1280 x 720 px, 60.00 fps'), findsOneWidget);
    // Default line = ui_helpers.default_line for 1280 x 720.
    expect(
      [
        for (final l in ['A x', 'A y', 'B x', 'B y']) field(tester, l),
      ],
      ['192', '600', '1088', '600'],
    );

    // 1st tap, centre of the shown image: (34 + 400, 225) -> (640, 360).
    await tapFrame(tester, const Offset(434, 225));
    expect((field(tester, 'A x'), field(tester, 'A y')), ('640', '360'));
    expect(find.text('Next tap sets point B.'), findsOneWidget);

    // Tap on the left bar (x < 34): ignored, still waiting for B.
    await tapFrame(tester, const Offset(10, 100));
    expect(find.text('Next tap sets point B.'), findsOneWidget);
    expect(field(tester, 'B x'), '1088');

    // 2nd tap: (34 + 100, 300) -> (160, 480) = B.
    await tapFrame(tester, const Offset(134, 300));
    expect((field(tester, 'B x'), field(tester, 'B y')), ('160', '480'));
    expect(find.text('Next tap sets point A.'), findsOneWidget);

    await tester.tap(startButton());
    await tester.pump();
    expect(server.startBody, {
      'line': {
        'a': {'x': 640, 'y': 360},
        'b': {'x': 160, 'y': 480},
      },
      'classes': [2, 3, 5, 7],
      'frame_step': 1,
      'max_seconds': 0.0,
    });

    await tester.pump(const Duration(milliseconds: 15)); // 1st poll: running
    expect(find.textContaining('Processing... 50 %'), findsOneWidget);
    expect(
      tester.widget<FilledButton>(startButton()).onPressed,
      isNull,
      reason: 'no second start while a job runs',
    );

    await tester.pump(const Duration(milliseconds: 15)); // 2nd poll: failed
    expect(find.text('The run failed: RuntimeError: boom'), findsOneWidget);
    final gets = server.jobGets;
    await tester.pump(const Duration(milliseconds: 100));
    expect(server.jobGets, gets, reason: 'polling stops after "failed"');
  });

  testWidgets('completed -> video, counts, CSV download', (tester) async {
    final server = FakeServer(jobAnswers: [running, completed]);
    await showPage(tester, server);
    await upload(tester);
    await tester.tap(startButton());
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 15));
    await tester.pump(const Duration(milliseconds: 15));

    expect(find.text('4. Results'), findsOneWidget);
    expect(find.text('VIDEO http://api.test/jobs/j1/video'), findsOneWidget);
    expect(
      find.textContaining('Run with: line A=(192, 600) -> B=(1088, 600)'),
      findsOneWidget,
    );
    expect(find.text('25'), findsWidgets); // B->A, total, car row

    await tester.tap(find.text('Download events CSV'));
    expect(opened, [Uri.parse('http://api.test/jobs/j1/events.csv')]);
  });

  testWidgets('bad line or no class -> Start disabled with a reason', (
    tester,
  ) async {
    await showPage(tester, FakeServer(jobAnswers: [running]));
    await upload(tester);
    expect(tester.widget<FilledButton>(startButton()).onPressed, isNotNull);

    await tester.enterText(find.byKey(const Key('field-A x')), 'abc');
    await tester.pump();
    expect(
      find.text('Line not usable: A x must be a whole number'),
      findsOneWidget,
    );
    expect(tester.widget<FilledButton>(startButton()).onPressed, isNull);

    await tester.enterText(find.byKey(const Key('field-A x')), '192');
    for (final name in ['car', 'motorcycle', 'bus', 'truck']) {
      await tester.tap(find.widgetWithText(FilterChip, name));
    }
    await tester.pump();
    expect(find.text('Choose at least one class.'), findsOneWidget);
    expect(tester.widget<FilledButton>(startButton()).onPressed, isNull);
  });

  testWidgets('upload error (400) is shown as a message', (tester) async {
    await showPage(
      tester,
      FakeServer(jobAnswers: [running], uploadStatus: 400),
    );
    await upload(tester);
    expect(find.text("Invalid input: 'clip.mp4' is empty"), findsOneWidget);
    expect(find.text('2. Counting line'), findsNothing);
  });

  testWidgets('polling stops when the page is gone', (tester) async {
    final server = FakeServer(jobAnswers: [running]);
    await showPage(tester, server);
    await upload(tester);
    await tester.tap(startButton());
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 15));
    expect(server.jobGets, greaterThan(0));

    await tester.pumpWidget(const SizedBox()); // page removed (disposed)
    final gets = server.jobGets;
    await tester.pump(const Duration(milliseconds: 100));
    expect(
      server.jobGets,
      lessThanOrEqualTo(gets + 1),
      reason: 'at most the request already on its way, then no more',
    );
  });
}
