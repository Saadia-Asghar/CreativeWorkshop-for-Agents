# RFC 0002: Detect the direction of text to shape or measure

- **Status:** proposed
- **Affects:** `font.shape.text@1`, `font.shape.measure@1`, [issue #340](https://github.com/imagine-art/CreativeWorkshop-for-Agents/issues/340)

## Problem

Both utilities lay text out left to right unless they are told otherwise, also when it is Urdu, Arabic or Hebrew. The run succeeds with a wrong result: letters join wrongly, the glyphs come out in reverse and the width is off. With DejaVu Sans at size 32, سلام measures 77.4 instead of 65.7.

`font.render.text` already detects the direction, so a preview and its measurement disagree.

## Proposal

Give `direction` in both contracts a third value, `auto`, and make it the default:

```yaml
direction: { type: string, enum: [auto, ltr, rtl], default: auto, description: "..." }
```

`auto` means right to left when the text has letters of a right-to-left script and no left-to-right letters (such as Latin, Cyrillic or Chinese) and no Latin, Arabic or Persian digits. All other text is left to right.

## Compatibility

- `ltr` and `rtl` work as before.
- Without a direction, only text made of right-to-left letters, with spaces and punctuation, gives a new result.
- Text that mixes both directions, such as سلام 2026, keeps today's result. Laying it out properly means splitting it into runs, which this proposal leaves out.
- No recipe in this repository uses either utility. The change is meant to stay within `@1`, because the old result for this text was wrong. If maintainers see the new default as breaking, it needs `@2`.

## Alternatives

- **Add `auto` but keep `ltr` as the default.** Nothing changes for existing calls, but people who don't know the setting still get wrong results.
- **Refuse right-to-left text without a direction.** This avoids wrong results but stops runs that finish today.
- **Split mixed text into runs.** This is the complete solution. It needs a bidirectional text library and changes what one list of glyphs means.

## Acceptance checks

- Urdu, Arabic and Hebrew words give the same result without a direction as with `rtl`.
- Latin, Chinese, digits (Latin, Arabic and Persian), empty text and mixed text give the same result without a direction as with `ltr`.
- Both utilities report the same direction and width for the same text.

A working version with these tests is on the branch [`feat/detect-text-direction`](https://github.com/Saadia-Asghar/CreativeWorkshop-for-Agents/tree/feat/detect-text-direction).
