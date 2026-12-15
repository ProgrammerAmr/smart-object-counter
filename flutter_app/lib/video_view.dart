/// Plays the annotated MP4 from the API, with play/pause and a seek bar.
///
/// A StatefulWidget, because it owns something with a life cycle: the
/// VideoPlayerController. It is created in initState(), and MUST be disposed
/// in dispose(), or the browser keeps the <video> element and its download.
///
/// On Web, video_player creates a normal HTML <video> element with the URL as
/// its source. The browser itself loads the file and seeks with HTTP Range
/// requests (the API answers 206, checked in M8 and in the M9 spike).
/// Autoplay with sound is blocked by browsers, so playback starts from the
/// play button (ADR-0011).
library;

import 'package:material_ui/material_ui.dart';
import 'package:video_player/video_player.dart';

class VideoView extends StatefulWidget {
  const VideoView({super.key, required this.url});

  final Uri url;

  @override
  State<VideoView> createState() => _VideoViewState();
}

class _VideoViewState extends State<VideoView> {
  late VideoPlayerController _controller;
  String? _error;

  @override
  void initState() {
    super.initState();
    _open(widget.url);
  }

  /// A new job gives a new URL: drop the old controller, open the new one.
  @override
  void didUpdateWidget(VideoView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.url != widget.url) {
      _controller.removeListener(_redraw);
      _controller.dispose();
      _open(widget.url);
    }
  }

  void _open(Uri url) {
    _error = null;
    _controller = VideoPlayerController.networkUrl(url);
    // The controller changes many times per second while playing (position).
    // We redraw on every change with setState, our only state tool.
    _controller.addListener(_redraw);
    _controller.initialize().catchError((Object error) {
      if (mounted) setState(() => _error = 'Cannot play the video: $error');
    });
  }

  void _redraw() {
    if (mounted) setState(() {});
  }

  @override
  void dispose() {
    _controller.removeListener(_redraw);
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final value = _controller.value;
    if (_error != null || value.hasError) {
      return Text(
        _error ?? 'Cannot play the video: ${value.errorDescription}',
        style: TextStyle(color: Theme.of(context).colorScheme.error),
      );
    }
    if (!value.isInitialized) {
      return const Padding(
        padding: EdgeInsets.all(16),
        child: Text('Loading the video...'),
      );
    }
    return Column(
      children: [
        AspectRatio(
          aspectRatio: value.aspectRatio,
          child: VideoPlayer(_controller),
        ),
        // allowScrubbing: click or drag on the bar = seekTo(that moment).
        VideoProgressIndicator(
          _controller,
          allowScrubbing: true,
          padding: const EdgeInsets.symmetric(vertical: 8),
        ),
        Row(
          children: [
            IconButton(
              tooltip: value.isPlaying ? 'Pause' : 'Play',
              icon: Icon(value.isPlaying ? Icons.pause : Icons.play_arrow),
              onPressed: () =>
                  value.isPlaying ? _controller.pause() : _controller.play(),
            ),
            Text('${_time(value.position)} / ${_time(value.duration)}'),
          ],
        ),
      ],
    );
  }

  /// 0:07.3 (minutes:seconds.tenths), enough to find a moment in a short clip.
  static String _time(Duration d) {
    final minutes = d.inMinutes;
    final seconds = (d.inMilliseconds % 60000) / 1000;
    return '$minutes:${seconds.toStringAsFixed(1).padLeft(4, '0')}';
  }
}
