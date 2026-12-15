/// Plain data classes for the API's JSON answers (docs/02, "HTTP API for
/// Flutter Web"), plus the parser for error bodies. No HTTP and no widgets.
///
/// Numbers are read as `num` and converted (`toDouble()`, `toInt()`): in the
/// browser, JSON `60.0` becomes a JavaScript number that Dart also sees as an
/// int, so `as double` would fail on Web for whole values.
library;

import 'dart:convert';

/// COCO class ids the API accepts (its VEHICLE_CLASSES) and their names.
/// Hard-coded here because the API has no "list classes" endpoint
/// (known API gap, ADR-0015). Same table as the Streamlit app's CLASS_NAMES.
const Map<int, String> classNames = {
  2: 'car',
  3: 'motorcycle',
  5: 'bus',
  7: 'truck',
};

/// Answer of POST /videos: `{video_id, width, height, fps}`.
class VideoInfo {
  const VideoInfo({
    required this.videoId,
    required this.width,
    required this.height,
    required this.fps,
  });

  factory VideoInfo.fromJson(Map<String, dynamic> json) => VideoInfo(
    videoId: json['video_id'] as String,
    width: (json['width'] as num).toInt(),
    height: (json['height'] as num).toInt(),
    fps: (json['fps'] as num).toDouble(),
  );

  final String videoId;
  final int width;
  final int height;
  final double fps;
}

/// The 3 job states of docs/02.
enum JobState {
  running,
  completed,
  failed;

  /// "running" -> JobState.running. An unknown word is an API change we do
  /// not understand: fail loudly instead of guessing.
  static JobState parse(String value) => JobState.values.firstWhere(
    (state) => state.name == value,
    orElse: () => throw FormatException('unknown job status "$value"'),
  );
}

/// The core's `Counts`: per direction, per class (majority class, ADR-0010),
/// and the total.
class Counts {
  const Counts({
    required this.byDirection,
    required this.byClass,
    required this.total,
  });

  factory Counts.fromJson(Map<String, dynamic> json) => Counts(
    byDirection: _intMap(json['by_direction'] as Map<String, dynamic>),
    byClass: {
      for (final MapEntry(:key, :value)
          in (json['by_class'] as Map<String, dynamic>).entries)
        key: _intMap(value as Map<String, dynamic>),
    },
    total: (json['total'] as num).toInt(),
  );

  /// {"A->B": n, "B->A": n}
  final Map<String, int> byDirection;

  /// {"car": {"A->B": n, "B->A": n}, ...}; empty when nothing crossed.
  final Map<String, Map<String, int>> byClass;
  final int total;

  int get aToB => byDirection['A->B'] ?? 0;
  int get bToA => byDirection['B->A'] ?? 0;

  static Map<String, int> _intMap(Map<String, dynamic> json) => {
    for (final e in json.entries) e.key: (e.value as num).toInt(),
  };
}

/// Answer of GET /jobs/{id}: `{status, progress}` + `counts` only when
/// completed + `error` only when failed.
class JobStatus {
  const JobStatus({
    required this.state,
    required this.progress,
    this.counts,
    this.error,
  });

  factory JobStatus.fromJson(Map<String, dynamic> json) {
    final state = JobState.parse(json['status'] as String);
    return JobStatus(
      state: state,
      progress: (json['progress'] as num).toDouble(),
      // Counts are final only after the run (ADR-0010): we read them only
      // for a completed job, even if a future API sent more.
      counts: state == JobState.completed && json['counts'] != null
          ? Counts.fromJson(json['counts'] as Map<String, dynamic>)
          : null,
      error: state == JobState.failed ? json['error'] as String? : null,
    );
  }

  final JobState state;

  /// Fraction 0.0-1.0 (never 0-100). It reaches 1.0 a moment before the job is
  /// completed, so the app waits for [state], not for progress == 1.0.
  final double progress;
  final Counts? counts;
  final String? error;
}

/// The text of an error body `{"detail": ...}`, or null if there is none.
///
/// The API sends two shapes (ADR-0014):
/// - a string, from HTTPException (400, 404, 409);
/// - a list of validation errors, from the 422 -> 400 handler, like
///   `[{"loc": ["body", "frame_step"], "msg": "Input should be ...", ...}]`.
String? errorDetail(String body) {
  final Object? json;
  try {
    json = jsonDecode(body);
  } on FormatException {
    return null; // not JSON (e.g. a proxy's HTML page)
  }
  if (json is! Map<String, dynamic>) return null;
  final detail = json['detail'];
  if (detail is String) return detail;
  if (detail is List) {
    final parts = [
      for (final item in detail)
        if (item is Map<String, dynamic>) _validationError(item),
    ];
    return parts.isEmpty ? null : parts.join('; ');
  }
  return null;
}

/// One validation error: "body.frame_step: Input should be a valid integer".
String _validationError(Map<String, dynamic> item) {
  final loc = item['loc'];
  final msg = item['msg'] ?? 'invalid value';
  return loc is List && loc.isNotEmpty ? '${loc.join('.')}: $msg' : '$msg';
}
