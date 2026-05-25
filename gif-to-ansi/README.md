# gif-to-ansi

Convert animated GIFs and short videos into truecolor ANSI terminal art.

Uses half-block characters (`▀`/`▄`) for 2:1 vertical resolution. Handles transparency and GIF disposal methods correctly so animated sprites don't jitter.

## Setup

```bash
pip install -r requirements.txt
```

For MP4/video support, also install ffmpeg (system-wide) or `imageio-ffmpeg` (included in requirements).

## Usage

```bash
# Play a GIF in terminal
python gif_to_ansi.py sprite.gif --play --width 40

# Save ANSI stream to file
python gif_to_ansi.py sprite.gif -o animation.ans --width 60

# Export individual frames + manifest
python gif_to_ansi.py sprite.gif --frames-dir ./frames --width 40

# Convert an MP4
python gif_to_ansi.py clip.mp4 -o clip.ans --fps 12 --width 80
```

### All options

| Flag                | Required | Default | Description                                      |
|---------------------|----------|---------|--------------------------------------------------|
| `input`             | Yes      | —       | Path to animated GIF or video file               |
| `-o` / `--output`   | No       | stdout  | Write ANSI stream to file                        |
| `--frames-dir`      | No       | —       | Export individual frame files + manifest.json     |
| `--width`           | No       | `80`    | Output width in terminal columns                 |
| `--fps`             | No       | source  | Override frame rate (required override for video) |
| `--loop-count`      | No       | `1`     | Number of loops (0 = forever with `--play`)      |
| `--play`            | No       | off     | Play animation live in terminal                  |
| `--white-is-space`  | No       | off     | Treat near-white pixels as transparent           |
| `--white-threshold` | No       | `238`   | RGB threshold for white-as-space                 |
| `--alpha-threshold` | No       | `16`    | Alpha values ≤ this become whitespace            |
| `--no-clear`        | No       | off     | Use cursor-home instead of clear-screen          |

### For AI agents

The `--frames-dir` output includes a `manifest.json` mapping each frame file to its delay:

```json
[
  { "file": "001.txt", "delayMs": 100 },
  { "file": "002.txt", "delayMs": 100 }
]
```
