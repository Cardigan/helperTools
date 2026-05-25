# helperTools

A collection of utility scripts for AI agents. Each tool lives in its own folder with dedicated dependencies and documentation.

## Tools

| Tool                                        | Description                                        |
|---------------------------------------------|----------------------------------------------------|
| [gif-to-ansi](./gif-to-ansi/)               | Convert animated GIFs/videos to ANSI terminal art  |
| [video-generation](./video-generation/)     | Generate videos from a key frame image (Gemini Veo)|

## Setup

1. **API keys** — Copy `.env.example` to `.env` at the repo root and fill in your keys:
   ```bash
   cp .env.example .env
   ```

2. **Dependencies** — Install per-tool:
   ```bash
   pip install -r video-generation/requirements.txt
   ```

## Calling from other repos

These scripts are designed to be called by AI agents from other repositories:

```bash
# From any directory
python C:\dev\vibeCode\helperTools\video-generation\generate_video.py \
  --image keyframe.png \
  --prompt "Slow dolly zoom" \
  --output video.mp4 \
  --json
```

The scripts automatically locate the `.env` file relative to their own location, so they work from any CWD.

## Skills

The `skills/` folder contains Copilot agent skill definitions (YAML templates). Copy these into your agent's repo or reference them in your `copilot-setup-steps.yml`.
