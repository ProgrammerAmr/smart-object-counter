/// The only file that talks HTTP to the FastAPI app (docs/02, ADR-0011).
///
/// One method per endpoint. Every answer is checked: both POSTs must answer
/// 201 Created, the GETs 200 OK. Anything else becomes an [ApiException] with
/// a message a person can act on. Widgets never see raw status codes.
///
/// The `http.Client` is passed in, so tests give a `MockClient` (from
/// package:http/testing.dart) and no server is needed.
library;

import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'config.dart';
import 'line_geometry.dart';
import 'models.dart';

/// Something went wrong with an API call. [statusCode] is null when the API
/// could not be reached at all (not running, or blocked by CORS).
class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}

class ApiClient {
  ApiClient({http.Client? client, this.baseUrl = apiBaseUrl})
    : _client = client ?? http.Client();

  final http.Client _client;
  final String baseUrl;

  Uri _uri(String path) => Uri.parse('$baseUrl$path');

  // ------------------------------------------------------------ endpoints

  /// POST /videos (multipart field "file") -> 201 + video info.
  /// On Web the picked file is in memory as bytes (there is no file path).
  Future<VideoInfo> uploadVideo(String filename, Uint8List bytes) async {
    final request = http.MultipartRequest('POST', _uri('/videos'))
      ..files.add(
        http.MultipartFile.fromBytes('file', bytes, filename: filename),
      );
    final response = await _call(
      () async => http.Response.fromStream(await _client.send(request)),
      expected: 201,
    );
    return VideoInfo.fromJson(_json(response));
  }

  /// GET /videos/{id}/first-frame -> JPEG bytes (shown with Image.memory).
  Future<Uint8List> firstFrame(String videoId) async {
    final response = await _call(
      () => _client.get(_uri('/videos/$videoId/first-frame')),
      expected: 200,
    );
    return response.bodyBytes;
  }

  /// POST /videos/{id}/jobs -> 201 + job id. Line points in VIDEO pixels.
  Future<String> startJob(
    String videoId, {
    required VideoPoint a,
    required VideoPoint b,
    required List<int> classes,
    required int frameStep,
    required double maxSeconds,
  }) async {
    final body = {
      'line': {
        'a': {'x': a.x, 'y': a.y},
        'b': {'x': b.x, 'y': b.y},
      },
      'classes': classes,
      'frame_step': frameStep,
      'max_seconds': maxSeconds,
    };
    final response = await _call(
      () => _client.post(
        _uri('/videos/$videoId/jobs'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode(body),
      ),
      expected: 201,
    );
    return _json(response)['job_id'] as String;
  }

  /// GET /jobs/{id} -> status, progress, counts (completed), error (failed).
  Future<JobStatus> getJob(String jobId) async {
    final response = await _call(
      () => _client.get(_uri('/jobs/$jobId')),
      expected: 200,
    );
    return JobStatus.fromJson(_json(response));
  }

  /// The annotated MP4. The browser's <video> element loads it itself and
  /// seeks with HTTP Range requests (206), so we only build the URL.
  Uri videoUrl(String jobId) => _uri('/jobs/$jobId/video');

  /// The events CSV. Opened in a new tab: the API's
  /// "Content-Disposition: attachment" makes Chrome save it as a file.
  Uri csvUrl(String jobId) => _uri('/jobs/$jobId/events.csv');

  // ------------------------------------------------------------- helpers

  /// Run one request and turn every failure into an [ApiException].
  Future<http.Response> _call(
    Future<http.Response> Function() request, {
    required int expected,
  }) async {
    final http.Response response;
    try {
      response = await request();
    } on http.ClientException {
      // In the browser a refused connection AND a CORS block look the same.
      throw ApiException(
        'Cannot reach the API at $baseUrl. Is uvicorn running, and is this '
        'page open on http://localhost:8080 (not 127.0.0.1)?',
      );
    }
    if (response.statusCode != expected) {
      throw ApiException(
        errorMessage(response.statusCode, response.body),
        statusCode: response.statusCode,
      );
    }
    return response;
  }

  Map<String, dynamic> _json(http.Response response) {
    try {
      return jsonDecode(response.body) as Map<String, dynamic>;
    } on Object {
      throw ApiException(
        'Unexpected answer from the API (not the JSON object we expected)',
        statusCode: response.statusCode,
      );
    }
  }
}

/// A clear message for an error status (docs/02: 400 / 404 / 409).
String errorMessage(int statusCode, String body) {
  final detail = errorDetail(body) ?? 'no details';
  return switch (statusCode) {
    400 => 'Invalid input: $detail',
    404 =>
      'Not found: $detail. Was the API restarted? It forgets videos and '
          'jobs on restart: upload the video again.',
    409 => 'Not possible right now: $detail',
    _ => 'API error (HTTP $statusCode): $detail',
  };
}
