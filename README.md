[![make.fun · news-image-20261127](https://make.fun/badge/news-image-20261127.svg)](https://make.fun/bounty/news-image-20261127?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261127)
[![rank](https://make.fun/badge/news-image-20261127/shangjf98-max/news-image-nov27-2026/rank.svg)](https://make.fun/bounty/news-image-20261127/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261127)
[![reward](https://make.fun/badge/news-image-20261127/shangjf98-max/news-image-nov27-2026/reward.svg)](https://make.fun/bounty/news-image-20261127?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261127)

# News image — Friday 27 November 2026

One image that sums up Friday 27 November 2026's world news: **38 stories,
7 regions, 12 fields** — 3 illustrated leads, 11 illustrated cards, 24 briefs,
plus a UTC timeline, a numbers strip, a dotted world map with numbered pins,
a DATE CHECK box of excluded older news, and a HOW SURE confidence legend.

Built for the [make.fun](https://make.fun) bounty
[`news-image-20261127`](https://make.fun/bounty/news-image-20261127)
("Sum up 27 November's world news in one image", $100).

## Run it

```sh
MAKEFUN_OUTPUT_DIR=/tmp/out python3 main.py
```

Writes a deterministic 1024×1024 PNG (`entry.png`, ≤ 1 MiB) to
`$MAKEFUN_OUTPUT_DIR`. Run it twice and the sha256 is identical.

Python 3.13 standard library only — no fonts, no image files, no network,
no third-party packages. Everything is drawn in code: a bytearray RGB canvas
rendered at 2× supersampling, box-filtered down with a tiny deterministic
dither, and written as PNG with `zlib` + `struct`. The masthead and headlines
use a hand-built vector serif glyph set; body text uses a clean vector sans.

## The day, in short

- **EU summit ends with no deal on the €45bn Ukraine loan** — 24 of 27 back it.
- **Russia fires 155 drones at Ukraine overnight** — 110 downed or suppressed.
- **Saudi strikes kill 11 in Yemen as Houthis target Riyadh.**

Every story happened or was first reported on Friday 27 November 2026;
claims are attributed and every item carries a confidence tag
(OFFICIAL / CONFIRMED / REPORTED / CLAIM / FORECAST) and a source.

## License

MIT — see [LICENSE](LICENSE).
