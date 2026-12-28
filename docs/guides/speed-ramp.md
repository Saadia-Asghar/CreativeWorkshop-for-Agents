# Ramp the speed of a video

Use this local FFmpeg edit to speed up and slow down an existing clip. It does not generate new footage. Try it from the repository root.

```sh
bin/cw run video.timeline.speed-ramp conformance/fixtures/video/clip.mp4 --preset impact --strength 0.8 -o impact.mp4
bin/cw run video.timeline.speed-ramp conformance/fixtures/video/clip.mp4 --preset bullet-time --focus 0.4 -o bullet.mp4
bin/cw run video.timeline.speed-ramp conformance/fixtures/video/clip.mp4 --preset custom --keyframes '[{"t":0,"speed":1},{"t":1,"speed":0.25},{"t":2,"speed":1}]' -o custom.mp4
```

The output keeps the picture size, with odd sides rounded down to even numbers. Its length changes with the speeds: slow sections make it longer, fast sections make it shorter.

- Presets: `impact`, `bullet-time`, `flash-in`, `flash-out`, `ramp-up`, `ramp-down`, `custom`. The default is `impact`.
- `strength` runs from 0 to 1 and defaults to 0.5. Higher values push the fast and slow speeds farther from normal.
- `focus` is where the hero moment sits, from 0 to 1, and defaults to 0.5. It is used by `impact` and `bullet-time`.
- Leave `easing` unset to use the preset timing. Set `linear`, `ease-in`, `ease-out`, or `ease-in-out` to change how the speed glides.
- `custom` needs 2 to 32 keyframes with increasing `t` in seconds inside the clip, and `speed` from 0.1 to 8. Speed 1 is normal, 0.5 is half speed, and 2 is double speed.
- Omit `fps` to keep the source frame rate, or 30 when that rate cannot be read. Set `fps` to write a constant rate.
- Sound is kept by default and retimed against the picture timeline with its pitch preserved. Set `--preserve_audio false` to drop it. A silent video stays silent.

The video must be at least 0.1 seconds long.
