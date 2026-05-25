#!/usr/bin/env python3
"""Generate a video from a key frame image using Google Gemini's Veo API.

Usage:
    python generate_video.py --image frame.png --prompt "Camera slowly zooms out" --output video.mp4

Exit codes:
    0  Success
    1  Generic / unexpected error
    2  Bad arguments or missing input file
    3  Missing API key / configuration
    4  API error
    5  Timeout waiting for generation
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Env loading
# ---------------------------------------------------------------------------

def _load_env(env_file: str | None = None) -> None:
    """Load .env file. Priority: explicit --env-file > repo-root .env > OS env."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        _log("python-dotenv not installed; relying on OS environment variables.")
        return

    if env_file:
        p = Path(env_file)
        if not p.is_file():
            _fail(f"--env-file '{env_file}' does not exist.", code=2)
        load_dotenv(p)
        return

    # Default: look for .env at the repo root (parent of video-generation/)
    repo_root = Path(__file__).resolve().parent.parent
    dotenv_path = repo_root / ".env"
    if dotenv_path.is_file():
        load_dotenv(dotenv_path)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _log(msg: str) -> None:
    """Progress / info to stderr so stdout stays clean for machine output."""
    print(msg, file=sys.stderr, flush=True)


def _fail(msg: str, *, code: int = 1, json_mode: bool = False) -> None:
    if json_mode:
        print(json.dumps({"ok": False, "error": msg}))
    else:
        print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def _resolve_image(image_arg: str):
    """Return (image_object, source_description) for the Gemini API."""
    from google.genai import types

    # URL
    if image_arg.startswith(("http://", "https://")):
        _log(f"Using image URL: {image_arg}")
        return types.Image(image_url=image_arg), image_arg

    # Local file
    p = Path(image_arg).resolve()
    if not p.is_file():
        _fail(f"Image file not found: {p}", code=2)

    _log(f"Using local image: {p}")
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }
    mime = mime_map.get(p.suffix.lower(), "image/png")
    image_bytes = p.read_bytes()
    return types.Image(image_bytes=image_bytes, mime_type=mime), str(p)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def generate_video(args: argparse.Namespace) -> None:
    from google import genai
    from google.genai import types

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        _fail(
            "GEMINI_API_KEY not set. Create a .env file from .env.example or set the env var.",
            code=3,
            json_mode=args.json,
        )

    client = genai.Client(api_key=api_key)

    image_obj, image_source = _resolve_image(args.image)

    _log(f"Model:        {args.model}")
    _log(f"Image:        {image_source}")
    _log(f"Prompt:       {args.prompt}")
    _log(f"Duration:     {args.duration}s")
    _log(f"Aspect ratio: {args.aspect_ratio}")
    _log(f"Output:       {args.output}")
    _log("")

    # Build config
    config = types.GenerateVideosConfig(
        aspect_ratio=args.aspect_ratio,
    )

    # Kick off generation
    try:
        _log("Submitting video generation request...")
        operation = client.models.generate_videos(
            model=args.model,
            prompt=args.prompt,
            image=image_obj,
            config=config,
        )
    except Exception as e:
        _fail(f"API request failed: {e}", code=4, json_mode=args.json)

    # Poll for completion
    _log("Waiting for video generation (this may take 1-5 minutes)...")
    start_time = time.time()
    while not operation.done:
        elapsed = time.time() - start_time
        if elapsed > args.timeout:
            _fail(
                f"Timed out after {args.timeout}s waiting for video generation.",
                code=5,
                json_mode=args.json,
            )
        _log(f"  Polling... ({int(elapsed)}s elapsed)")
        time.sleep(args.poll_interval)
        try:
            operation = client.operations.get(operation)
        except Exception as e:
            _fail(f"Polling failed: {e}", code=4, json_mode=args.json)

    elapsed = int(time.time() - start_time)

    # Extract result
    if not operation.response or not operation.response.generated_videos:
        _fail("Generation completed but returned no videos.", code=4, json_mode=args.json)

    generated_video = operation.response.generated_videos[0]

    # Save output
    output_path = Path(args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        generated_video.video.save(str(output_path))
    except Exception as e:
        _fail(f"Failed to save video: {e}", code=1, json_mode=args.json)

    _log(f"\nVideo saved to: {output_path}  ({elapsed}s)")

    # Machine-readable result
    result = {
        "ok": True,
        "output": str(output_path),
        "model": args.model,
        "duration": args.duration,
        "aspect_ratio": args.aspect_ratio,
        "generation_time_seconds": elapsed,
    }

    if args.json:
        print(json.dumps(result))
    else:
        print(str(output_path))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a video from a key frame image using Google Gemini Veo.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--image", required=True,
        help="Path to a local image file or an HTTPS URL to use as the key frame.",
    )
    parser.add_argument(
        "--prompt", required=True,
        help="Text prompt describing the desired video motion / scene.",
    )
    parser.add_argument(
        "--output", required=True,
        help="Path where the generated video will be saved (e.g. output.mp4).",
    )
    parser.add_argument(
        "--duration", type=int, default=8, choices=[5, 6, 7, 8],
        help="Video duration in seconds (default: 8).",
    )
    parser.add_argument(
        "--aspect-ratio", default="16:9", choices=["16:9", "9:16"],
        help="Aspect ratio (default: 16:9).",
    )
    parser.add_argument(
        "--model", default="veo-3.1-generate-preview",
        help="Veo model name (default: veo-3.1-generate-preview).",
    )
    parser.add_argument(
        "--timeout", type=int, default=600,
        help="Max seconds to wait for generation (default: 600).",
    )
    parser.add_argument(
        "--poll-interval", type=int, default=10,
        help="Seconds between status polls (default: 10).",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Output result as JSON to stdout (for agent consumption).",
    )
    parser.add_argument(
        "--env-file",
        help="Path to a .env file (overrides default repo-root .env).",
    )

    args = parser.parse_args()

    _load_env(args.env_file)
    generate_video(args)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}), file=sys.stdout)
        print(f"Unexpected error: {e}", file=sys.stderr)
        sys.exit(1)
