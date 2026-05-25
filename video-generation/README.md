# video-generation

Generate videos from a key frame image using Google Gemini's Veo API.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Create a `.env` file at the repo root (copy from `.env.example`):
   ```bash
   cp ../.env.example ../.env
   # Edit ../.env and add your GEMINI_API_KEY
   ```

   Get an API key at: https://aistudio.google.com/app/apikey

## Usage

```bash
python generate_video.py \
  --image path/to/keyframe.png \
  --prompt "Camera slowly zooms out revealing a cityscape" \
  --output output_video.mp4
```

### All options

| Flag               | Required | Default                       | Description                          |
|--------------------|----------|-------------------------------|--------------------------------------|
| `--image`          | Yes      | —                             | Local path or URL to key frame image |
| `--prompt`         | Yes      | —                             | Text prompt for the video            |
| `--output`         | Yes      | —                             | Output file path                     |
| `--duration`       | No       | `8`                           | Duration in seconds (5–8)            |
| `--aspect-ratio`   | No       | `16:9`                        | `16:9` or `9:16`                     |
| `--model`          | No       | `veo-3.1-generate-preview`    | Veo model name                       |
| `--timeout`        | No       | `600`                         | Max wait time in seconds             |
| `--poll-interval`  | No       | `10`                          | Seconds between status polls         |
| `--json`           | No       | `false`                       | Output JSON result to stdout         |
| `--env-file`       | No       | repo root `.env`              | Custom `.env` file path              |

### For AI agents

Use `--json` for structured output:

```bash
python generate_video.py \
  --image keyframe.png \
  --prompt "Slow zoom out" \
  --output video.mp4 \
  --json
```

**stdout** (JSON):
```json
{
  "ok": true,
  "output": "C:\\path\\to\\video.mp4",
  "model": "veo-3.1-generate-preview",
  "duration": 8,
  "aspect_ratio": "16:9",
  "generation_time_seconds": 120
}
```

**Exit codes**: `0` success · `2` bad args · `3` missing API key · `4` API error · `5` timeout
