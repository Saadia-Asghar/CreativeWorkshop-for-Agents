# RFC 0004. Recognize camera RAW photos as a distinct media type

- **Status** Proposed
- **Affects** Media types, [PR #347](https://github.com/imagine-art/CreativeWorkshop-for-Agents/pull/347)

## Problem

A camera RAW file can contain the full sensor data alongside a small rendered preview. General image tools can open the preview and produce a successful edit of only that preview. People need an explicit development step that reads the sensor data before they crop, resize or edit the photo.

## Proposal

Register `RawImage` in the image domain with DNG as its interchange format. Recognize DNG, CR2, CR3, CRW, NEF, NRW, ARW, SR2, RAF, ORF, RW2, RWL, PEF, SRW, DCR and KDC by extension. An extension identifies the kind of file. The developer still checks whether it can read the specific camera and compression mode.

`image.format.develop-raw@1` accepts a `RawImage` and returns an `Image`. A pipeline can feed that image into existing image utilities. A tool that expects a rendered image keeps requiring `Image`.

## Compatibility

The new extensions are currently unclaimed by the media registry. Existing image extensions and utility contracts keep their behavior. The short name `format.develop-raw` resolves in the image domain for a RAW input.

## Alternatives

- Classify RAW as `Image`. This lets preview-aware readers act on the embedded picture when the person meant to edit the full photo.
- Accept `Any` at the developer. Unsupported files would pass pipeline type checks and fail later, and search would offer the developer for unrelated inputs.

## Acceptance checks

- Identify the listed extensions, including mixed-case forms, as `RawImage`. Keep existing image and data recognition.
- Plan and run a pipeline that develops a DNG and then resizes the resulting image.
- Reject a RAW file passed directly to an ordinary image input with guidance to develop it first.
- Report unsupported or damaged RAW inputs clearly. Verify that a successful output is the developed sensor image and retains the selected 8- or 16-bit settings.
