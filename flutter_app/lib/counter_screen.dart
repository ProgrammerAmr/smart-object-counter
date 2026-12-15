/// The one page of the app. Same steps as the Streamlit app (M6):
/// 1. upload an MP4, 2. tap two points (or type 4 numbers) for the line,
/// 3. classes, frame step, first N seconds, Start, progress,
/// 4. results: video (play + seek), counts, CSV download.
///
/// All data that changes lives in _CounterScreenState and changes ONLY inside
/// setState(), which tells Flutter to call build() again (ADR-0011: no
/// Provider/Riverpod/Bloc).
///
/// Everything that talks to the outside world is passed in through the
/// constructor (the API client, the file picker, "open a URL", the video
/// player). main.dart passes the real ones; the widget test passes fakes, so
/// it runs without a server, a browser or a file dialog.
library;

import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api_client.dart';
import 'counts_table.dart';
import 'line_geometry.dart';
import 'line_painter.dart';
import 'models.dart';
import 'video_view.dart';

/// A video file chosen by the user: its name and its bytes. On Web there is no
/// file path, only the bytes in browser memory.
class PickedVideo {
  const PickedVideo(this.name, this.bytes);

  final String name;
  final Uint8List bytes;
}

/// The real picker: the browser's file dialog (file_picker package).
/// Returns null when the user cancels.
Future<PickedVideo?> pickVideoWithDialog() async {
  final file = await FilePicker.pickFile(
    type: FileType.custom,
    allowedExtensions: ['mp4', 'mpeg4'], // same rule as the API (FR-1)
  );
  if (file == null) return null;
  return PickedVideo(file.name, await file.readAsBytes());
}

/// The real "open a URL": a new browser tab. For the CSV the API answers with
/// "Content-Disposition: attachment", so Chrome saves the file instead.
/// Note: on Web, launchUrl always returns true (it cannot see a popup blocker).
void openInNewTab(Uri url) => launchUrl(url, webOnlyWindowName: '_blank');

Widget defaultVideoBuilder(Uri url) => VideoView(url: url);

class CounterScreen extends StatefulWidget {
  const CounterScreen({
    super.key,
    required this.api,
    this.pickVideo = pickVideoWithDialog,
    this.openUrl = openInNewTab,
    this.videoBuilder = defaultVideoBuilder,
    this.pollInterval = const Duration(seconds: 1),
  });

  final ApiClient api;
  final Future<PickedVideo?> Function() pickVideo;
  final void Function(Uri url) openUrl;
  final Widget Function(Uri url) videoBuilder;

  /// Pause between two GET /jobs/{id} calls.
  final Duration pollInterval;

  @override
  State<CounterScreen> createState() => _CounterScreenState();
}

class _CounterScreenState extends State<CounterScreen> {
  // 1. The uploaded video.
  String? _fileName;
  VideoInfo? _video;
  Uint8List? _frame; // first frame, JPEG bytes

  // 2. The line: the 4 number fields are the source of truth (as in
  //    Streamlit). Taps only write into them.
  final _ax = TextEditingController();
  final _ay = TextEditingController();
  final _bx = TextEditingController();
  final _by = TextEditingController();
  List<VideoPoint> _taps = []; // taps of the current line: 0, 1 or 2

  // 3. Settings.
  final Set<int> _classes = {...classNames.keys}; // all 4 on by default
  int _frameStep = 1; // ADR-0009
  final _maxSeconds = TextEditingController(text: '0');

  // Job and messages.
  bool _busy = false; // an upload or a "start" request is on its way
  String? _error; // last error message, shown in red
  String? _jobId;
  JobStatus? _job;
  String _runSummary = '';
  final _clock = Stopwatch(); // elapsed time of the job, measured here

  @override
  void initState() {
    super.initState();
    // Typing in a field changes the line: redraw (painter + Start button).
    for (final c in [_ax, _ay, _bx, _by, _maxSeconds]) {
      c.addListener(_redraw);
    }
  }

  void _redraw() => setState(() {});

  @override
  void dispose() {
    // A running _poll loop sees !mounted and stops by itself.
    for (final c in [_ax, _ay, _bx, _by, _maxSeconds]) {
      c.dispose();
    }
    super.dispose();
  }

  // ------------------------------------------------------------ derived

  LineInput? get _line {
    final video = _video;
    if (video == null) return null;
    return parseLineInputs(
      _ax.text,
      _ay.text,
      _bx.text,
      _by.text,
      video.width,
      video.height,
    );
  }

  /// "first N seconds": a number >= 0 (0 = whole video), else null.
  double? get _maxSecondsValue {
    final value = double.tryParse(_maxSeconds.text.trim());
    return value != null && value.isFinite && value >= 0 ? value : null;
  }

  bool get _running => _job?.state == JobState.running;

  bool get _canStart =>
      _video != null &&
      (_line?.isValid ?? false) &&
      _classes.isNotEmpty &&
      _maxSecondsValue != null &&
      !_busy &&
      !_running;

  void _setFields(VideoPoint a, VideoPoint b) {
    _ax.text = '${a.x}';
    _ay.text = '${a.y}';
    _bx.text = '${b.x}';
    _by.text = '${b.y}';
  }

  // ------------------------------------------------------------- actions

  Future<void> _upload() async {
    final picked = await widget.pickVideo();
    if (picked == null || !mounted) return; // dialog cancelled
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final info = await widget.api.uploadVideo(picked.name, picked.bytes);
      final frame = await widget.api.firstFrame(info.videoId);
      if (!mounted) return;
      setState(() {
        // A new video: reset the line and forget the previous job (its
        // _poll loop sees the changed _jobId and stops).
        _fileName = picked.name;
        _video = info;
        _frame = frame;
        final (a, b) = defaultLine(info.width, info.height);
        _setFields(a, b);
        _taps = [];
        _jobId = null;
        _job = null;
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// A tap on the frame box. [box] is the size of the WHOLE box, bars included.
  void _onTap(Offset position, Size box) {
    final video = _video!;
    final point = displayToVideo(
      position,
      box,
      Size(video.width.toDouble(), video.height.toDouble()),
    );
    if (point == null) return; // tap on an empty bar: ignored
    setState(() {
      _taps = addTap(_taps, point);
      // 1st tap -> A fields, 2nd tap -> B fields.
      final (x, y) = _taps.length == 1 ? (_ax, _ay) : (_bx, _by);
      x.text = '${point.x}';
      y.text = '${point.y}';
    });
  }

  Future<void> _start() async {
    final video = _video!;
    final line = _line!;
    final classes = [..._classes]..sort();
    final maxSeconds = _maxSecondsValue!;
    setState(() {
      _busy = true;
      _error = null;
      _job = null;
    });
    try {
      final jobId = await widget.api.startJob(
        video.videoId,
        a: line.a!,
        b: line.b!,
        classes: classes,
        frameStep: _frameStep,
        maxSeconds: maxSeconds,
      );
      if (!mounted) return;
      setState(() {
        _jobId = jobId;
        _job = const JobStatus(state: JobState.running, progress: 0);
        _runSummary =
            'Run with: line A=${line.a} -> B=${line.b}, classes '
            '${classes.map((c) => classNames[c]).join(', ')}, frame step '
            '$_frameStep, '
            '${maxSeconds > 0 ? 'first ${_number(maxSeconds)} s' : 'whole video'}';
        _clock
          ..reset()
          ..start();
      });
      _poll(jobId); // not awaited: it runs on its own until the job ends
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Ask GET /jobs/{id} every [CounterScreen.pollInterval] until the job ends.
  ///
  /// A loop with await (not Timer.periodic): the next request is sent only
  /// after the previous answer came back, so requests never pile up.
  /// It stops when: the job is completed or failed; an error happens (e.g.
  /// 404 after an API restart); the page is gone (!mounted); or a new upload
  /// or job replaced this one (jobId != _jobId).
  Future<void> _poll(String jobId) async {
    while (true) {
      await Future<void>.delayed(widget.pollInterval);
      if (!mounted || jobId != _jobId) return;
      try {
        final status = await widget.api.getJob(jobId);
        if (!mounted || jobId != _jobId) return;
        setState(() => _job = status);
        if (status.state != JobState.running) {
          _clock.stop();
          return;
        }
      } on ApiException catch (e) {
        if (!mounted || jobId != _jobId) return;
        _clock.stop();
        setState(() {
          _error = '${e.message} (stopped checking the job)';
          _job = null; // unknown now; Start is enabled again
        });
        return;
      }
    }
  }

  static String _number(double v) =>
      v == v.roundToDouble() ? v.toInt().toString() : v.toString();

  // --------------------------------------------------------------- build

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Smart Object Counter')),
      body: SingleChildScrollView(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 900),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Upload a traffic video, draw a line, count the '
                    'vehicles that cross it.',
                  ),
                  if (_error != null) _errorBox(_error!),
                  ..._uploadSection(),
                  if (_video != null) ...[
                    ..._lineSection(_video!),
                    ..._settingsSection(),
                    ..._jobSection(),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _heading(String text) => Padding(
    padding: const EdgeInsets.only(top: 24, bottom: 8),
    child: Text(text, style: Theme.of(context).textTheme.titleLarge),
  );

  Widget _errorBox(String message) => Container(
    width: double.infinity,
    margin: const EdgeInsets.only(top: 12),
    padding: const EdgeInsets.all(12),
    color: Theme.of(context).colorScheme.errorContainer,
    child: Text(
      message,
      style: TextStyle(color: Theme.of(context).colorScheme.onErrorContainer),
    ),
  );

  List<Widget> _uploadSection() => [
    _heading('1. Upload a video (MP4)'),
    Row(
      children: [
        FilledButton.icon(
          onPressed: _busy || _running ? null : _upload,
          icon: const Icon(Icons.upload_file),
          label: const Text('Choose MP4...'),
        ),
        const SizedBox(width: 12),
        if (_busy && _video == null) const Text('Uploading...'),
      ],
    ),
    if (_video != null)
      Padding(
        padding: const EdgeInsets.only(top: 8),
        child: Text(
          '$_fileName: ${_video!.width} x ${_video!.height} px, '
          '${_video!.fps.toStringAsFixed(2)} fps',
        ),
      ),
  ];

  List<Widget> _lineSection(VideoInfo video) {
    final line = _line;
    final videoSize = Size(video.width.toDouble(), video.height.toDouble());
    return [
      _heading('2. Counting line'),
      const Text(
        'Tap two points on the frame: the 1st tap is A, the 2nd is B (a 3rd '
        'tap starts again at A). Or type the numbers below, in pixels of the '
        'original video. The arrow shows the A->B direction: a vehicle '
        'crossing the line in the arrow\'s direction counts as A->B, the '
        'other way as B->A.',
      ),
      const SizedBox(height: 8),
      LayoutBuilder(
        builder: (context, constraints) {
          // A fixed-height box as wide as the page. The frame is drawn inside
          // it with BoxFit.contain, so empty bars appear on two sides.
          final box = Size(constraints.maxWidth, 450);
          // The GestureDetector covers the WHOLE box (bars included):
          // displayToVideo decides what a tap on a bar means (nothing).
          return GestureDetector(
            key: const Key('frame-box'),
            onTapDown: (details) => _onTap(details.localPosition, box),
            child: Container(
              width: box.width,
              height: box.height,
              color: Colors.black87, // makes the bars visible
              child: Stack(
                fit: StackFit.expand,
                children: [
                  Image.memory(_frame!, fit: BoxFit.contain),
                  CustomPaint(
                    painter: LinePainter(
                      a: line?.a,
                      b: line?.b,
                      video: videoSize,
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Text('Next tap sets point ${_taps.length == 1 ? 'B' : 'A'}.'),
      ),
      Row(
        children: [
          for (final (label, controller) in [
            ('A x', _ax),
            ('A y', _ay),
            ('B x', _bx),
            ('B y', _by),
          ])
            Expanded(
              child: Padding(
                padding: const EdgeInsets.only(right: 8),
                child: TextField(
                  key: Key('field-$label'),
                  controller: controller,
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(
                    labelText: label,
                    border: const OutlineInputBorder(),
                  ),
                ),
              ),
            ),
        ],
      ),
      if (line != null && !line.isValid)
        _errorBox('Line not usable: ${line.error}'),
    ];
  }

  List<Widget> _settingsSection() => [
    _heading('3. Settings'),
    const Text('Classes to count'),
    Wrap(
      spacing: 8,
      children: [
        for (final MapEntry(key: id, value: name) in classNames.entries)
          FilterChip(
            label: Text(name),
            selected: _classes.contains(id),
            onSelected: (on) =>
                setState(() => on ? _classes.add(id) : _classes.remove(id)),
          ),
      ],
    ),
    if (_classes.isEmpty) const Text('Choose at least one class.'),
    const SizedBox(height: 12),
    Row(
      children: [
        const Text('Frame step (process every Nth frame): '),
        DropdownButton<int>(
          value: _frameStep,
          items: [
            for (final step in [1, 2, 3])
              DropdownMenuItem(value: step, child: Text('$step')),
          ],
          onChanged: (step) => setState(() => _frameStep = step!),
        ),
      ],
    ),
    const Text(
      '1 = every frame (default, ADR-0009). 2-3 is faster but '
      'can miss fast vehicles.',
    ),
    const SizedBox(height: 12),
    SizedBox(
      width: 360,
      child: TextField(
        key: const Key('field-max-seconds'),
        controller: _maxSeconds,
        keyboardType: TextInputType.number,
        decoration: InputDecoration(
          labelText: 'Process only the first N seconds (0 = whole video)',
          border: const OutlineInputBorder(),
          errorText: _maxSecondsValue == null ? 'a number >= 0, please' : null,
        ),
      ),
    ),
    const SizedBox(height: 16),
    FilledButton(
      onPressed: _canStart ? _start : null,
      child: const Text('Start'),
    ),
  ];

  List<Widget> _jobSection() {
    final job = _job;
    if (job == null) return [];
    final seconds = _clock.elapsed.inSeconds;
    return switch (job.state) {
      JobState.running => [
        const SizedBox(height: 16),
        LinearProgressIndicator(value: job.progress),
        const SizedBox(height: 4),
        Text(
          'Processing... ${(job.progress * 100).floor()} % '
          '($seconds s; the first seconds load the model)',
        ),
      ],
      JobState.failed => [
        _errorBox('The run failed: ${job.error ?? 'no details'}'),
      ],
      JobState.completed => [
        _heading('4. Results'),
        Text(_runSummary),
        const SizedBox(height: 8),
        widget.videoBuilder(widget.api.videoUrl(_jobId!)),
        const SizedBox(height: 16),
        if (job.counts != null) CountsTable(counts: job.counts!),
        const SizedBox(height: 8),
        Text('Done in about $seconds s (time measured in the app).'),
        const SizedBox(height: 8),
        OutlinedButton.icon(
          // openUrl is called at once inside the click (no await before
          // it), so Chrome allows the new tab.
          onPressed: () => widget.openUrl(widget.api.csvUrl(_jobId!)),
          icon: const Icon(Icons.download),
          label: const Text('Download events CSV'),
        ),
      ],
    };
  }
}
