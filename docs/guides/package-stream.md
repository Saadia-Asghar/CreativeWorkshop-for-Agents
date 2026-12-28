# Package a video for adaptive streaming

Use this local FFmpeg step to turn one video into an HLS or DASH bundle. The result is a ZIP archive. Try it from the repository root.

```sh
bin/cw run video.encode.package-stream conformance/fixtures/video/clip.mp4 -o hls.zip
bin/cw run video.encode.package-stream conformance/fixtures/video/clip.mp4 --format dash --segment_duration 2 -o dash.zip
bin/cw run video.encode.package-stream conformance/fixtures/video/clip.mp4 --ladder '["720p","480p"]' -o ladder.zip
```

HLS writes `master.m3u8`, one `v0/index.m3u8` playlist per rendition, and `.ts` segments. DASH writes `manifest.mpd`, init segments, and `.m4s` media segments. Both archives also contain `manifest.json`, which lists the renditions.

Each HLS rendition must play through the master before the ZIP is written. For a very short clip that cannot produce a complete HLS master, try a longer video or select DASH.

- `format` is `hls` by default, or `dash`.
- Omit `ladder` to use 1080, 720 and 480. Give heights such as `720` or `"720p"`, or objects with `height` and optional `video_bitrate` and `audio_bitrate` in kbps. A JSON text list works too.
- Heights above the source are lowered to the source height, and repeats are removed. If every requested height is above the source, the source size is kept as one rendition. Odd sizes are rounded down to even numbers. DASH keeps the same display shape across renditions, including when rounding changes a rendition's pixel dimensions.
- `segment_duration` is the target segment length in seconds, from 1 to 30, default 4.
- `audio_bitrate` is the sound bitrate in kbps, default 96. A silent video is packaged without sound.
