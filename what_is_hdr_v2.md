# What is HDR, really (v2 script)

How to read this: each **SCENE** is roughly one screenful of the final page, top to bottom.
`[ON SCREEN]` says what the reader sees. Quoted text is draft prose in the final voice, meant to be rewritten.
`[DEMO]` marks where an interactive piece goes and what the reader does with it.

Audience: engineers / HN. Engaging stuff first, mechanics later. The reader should know *what* HDR is and *why it's annoying* before we ever say "quantization".

---

## SCENE 1. Cold open: do you see a difference?

[ON SCREEN] Title, then immediately an SDR/HDR comparison of a photo with obvious light sources (photo TBD: needs to be much better than the stained glass). No explanation of what to look for.

[DEMO] Comparison, real HDR by default, with a short warning next to the toggle: "HDR-capable doesn't mean good HDR. Battery saver, your brightness setting and the panel itself can make these look identical."

Then a fork:

> If the right one glows: that's HDR.
>
> If they look the same, you're not alone. On a Galaxy S26 FE and a Pixel 10 they look identical with battery saver on, and only slightly different with it off. On a Samsung S95F TV the difference is huge. Same file, same browser engine. This is the most honest introduction to HDR there is: what you see depends on your display, its settings, the OS, and the app, and nobody tells you which one is in charge.

The rest of the article explains why.

TODO: test on an iPhone (the common denominator for readers), and pick the replacement photo.

## SCENE 2. The real world is way brighter than your screen

[ON SCREEN] Short paragraph, then the brightness ladder full width.

[DEMO] Brightness ladder, log scale. Top half: real-world things (starlight, a desk, blue sky, a bulb filament, the sun at ~1.6 billion nits). Bottom half: what screens can emit, one dot per screen type at its max. The reader drags nothing yet, just looks at the gap.

> A sheet of paper on your desk is maybe 100 nits. The sky outside is thousands. A light bulb filament is millions. Your monitor tops out at a few hundred.
>
> So every picture you've ever seen on a screen has been squashed. A lamp in a photo is the same white as a shirt. HDR displays don't fix this, nothing could, but they buy back some headroom: a small bright spot can now be 5–10x brighter than "white". That's the window in the photo above.

## SCENE 3. "My camera has had HDR since 2012"

[ON SCREEN] Opens with the paraphrased misconception in italics (not quoted from anyone). Then the camera row of the ladder comes alive.

[DEMO] Same ladder, now with the camera row: dropdown (phone, phone multi-frame, entry DSLR, high-end, cinema) and an exposure slider that slides the camera's window across the scale, all the way over the sun.

> You'll hear this a lot: my camera shoots 14 stops of dynamic range, that's more than an HDR TV, so what's the fuss?
>
> Slide the camera window around. A camera's dynamic range is a ratio, brightest to darkest in one shot, and the exposure decides where that window sits. It can sit over the sun. A display's HDR rating is about how much light it can actually *emit*. Those aren't the same kind of number, and you can't compare them.
>
> There are three things people call "dynamic range": what a camera records (a ratio), what a display can emit (peak nits), and how a signal writes brightness down (a format). HDR TV is about the last two.

## SCENE 4. The weird part: HDR is absolute

[ON SCREEN] One small table, SDR vs HDR10, four rows: transfer function, what "1.0" means, bits, gamut. Then prose.

> In SDR, numbers are relative. 255 means "as bright as this screen's white", and you choose how bright that is with the brightness slider. SDR has no maximum.
>
> HDR10 (and Dolby Vision) use a transfer function called PQ, where every code value means an exact number of nits. Code 520 is 100 nits. On every TV. In every room.

Then three myth callouts, short, side by side or stacked:
- "SDR is 100 nits." No: that's a grading-room reference (BT.1886/BT.2035), not the signal.
- "Paper white is 203 nits." No: that's BT.2408's guideline for mixing SDR into HDR.
- "HDR is 10,000 nits." That's just where the PQ scale ends. Films are mastered on 1,000 or 4,000 nit monitors.

## SCENE 5. What movies actually do with it

[ON SCREEN] Prose first, then the room demo.

> Here's the punchline: most HDR movies are dark. Faces and walls sit at the same tens of nits as in SDR, and highlights often stop at a few hundred nits, even though the film was mastered on a 1,000-nit monitor. BT.2020 colors beyond P3 are so saturated they look fake, so they show up in, say, a lightsaber, and almost nowhere else.
>
> So you often get neither the brightness nor the colors. What you do get is absolute values, graded for a pitch-black room. Watch it at 2pm with the curtains open:

[DEMO] Night street scene on a "TV" in a room. Slider: room lighting (dark → sunny). Toggle: HDR accurate mode (brightness slider locked) vs SDR (brightness slider works). The reader raises the room light, watches the shadows drown, and can't fix it in HDR mode.

> Filmmaker mode is still the right choice: no boosted colors, no sharpening, no motion smoothing. That's also why it won't help you here: it shows exactly the nits the colorist saw. Great for the director. Your living room isn't a grading suite.
>
> Windows got this one right, by the way: in HDR mode there's a single slider for how bright SDR content should be. It's a brightness knob, which is what everyone actually wants.

## SCENE 6. Games: where it goes wrong the most

[ON SCREEN] Short intro, then the big tone-mapping playground, then a failure list.

> Games should be the best case. They render every frame in floating point, with real light values and no ceiling, and could fit the result to *your* screen exactly. That step is called tone mapping.

[DEMO] Tone mapping playground: procedural room with a 24,000-nit bulb and a sunlit window. Buttons: clip / Reinhard / filmic / "game assumes 4,000 nits". Display peak dropdown, exposure slider, "highlight clipped pixels" checkbox. Hovering shows scene nits → display nits. Curve with histogram below.

> Pick "game assumes 4,000 nits" on a 400-nit screen and the sky blows out. That's a real and common bug. Others: the SDR grade simply stretched up, UI at the wrong brightness, and grey raised blacks from decoding SDR with the sRGB formula instead of gamma 2.2:

[DEMO] Small raised-blacks strip: the same dark ramp decoded two ways.

> These are fixable, because the game has all the data. Projects like RenoDX and Luma replace games' tone mapping with correct ones, and they exist because studios keep getting it wrong.

## SCENE 7. Under the hood: why a new curve was needed

[ON SCREEN] A visual break / section header like "How it actually works". From here on it's for people who want the mechanics. Close to the original notes in tone.

> Pixels are just numbers. What those numbers mean, which real-world color and how bright, is set by a color space: three primaries, a white point, and a transfer function. If a file doesn't say, it's sRGB by convention. Without that agreement the numbers would mean nothing.
>
> The transfer function is the interesting part. Light is linear, your eyes aren't. You can tell 1% from 2% easily, but not 98% from 99%. If you slice 0–1 into 256 equal steps of light, you waste most of them on brights and get banding in the darks.

[DEMO] Quantization lab (rewrite of the original gradient experiments): gamma vs equal-light toggle, bits slider 1–8, "zoom into darkest 25%", stored code values labelled under the ramp.

> So we encode with a curve first. With gamma 2.2, half the light (0.5) is stored as 0.5^(1/2.2) ≈ 0.73, so 0.73 × 255 ≈ 186. Code 1 is now 0.0005% of white instead of 0.4%.
>
> Now stretch that same gamma curve over 0–10,000 nits and the darks fall apart again. PQ was built from measurements of the eye's contrast sensitivity at every brightness level, so steps stay just below what you can see, from 0.0001 to 10,000 nits.

[DEMO] PQ curve explorer: drag a 10-bit code value, read nits. Below it, a table of how many code values each brightness decade gets (PQ 10/12-bit, gamma stretched to 10k, linear, SDR).

> That's also why HDR needs 10 bits: more range spread over the same 256 steps would band. Range and bit depth aren't two features, they're one. And no, the extra steps near black don't show you more shadow detail. They stop banding. In a lit room, reflections off the screen bury everything under about a nit anyway.

## SCENE 8. TL;DR

[ON SCREEN] Five or six lines at the very end, each linking back to its scene. Then sources.

- HDR = bright highlights.
- Camera DR, display brightness and HDR formats are three different things.
- HDR10 is absolute, SDR is relative. That's the root of most annoyances.
- Most movies don't use the range, but you still lose the brightness knob.
- Games could do it perfectly, and often don't.
- PQ + 10 bits exist so you can describe 0–10,000 nits without banding.

## Appendix (collapsed asides)

- YUV / Y'CbCr: why video isn't RGB (the original note's paragraph, nearly as is).
- CIE xy diagram with sRGB / P3 / BT.2020 triangles.
- Why "gamma": CRT history.
- Alphabet soup: HDR10, Dolby Vision, HDR10+, HLG, gain maps, DisplayHDR.

## Dropped from v1

Mix-a-color, white-point slider, squint/stripes test, decode-a-pixel table, linear-light ramp, the separate "see it for yourself" section.

## Open questions

1. Is Scene 3 (camera myth) strong enough as the second hook, or should it come before the ladder?
2. Should games stay here, or become their own follow-up post?
