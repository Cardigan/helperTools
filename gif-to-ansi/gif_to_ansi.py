#!/usr/bin/env python3
"""Convert an animated GIF or short video into ANSI-colored terminal art.

The converter preserves each frame as a fixed-width rectangle. Transparent
pixels, and optionally near-white pixels, are emitted as literal spaces instead
of being trimmed so animated sprites do not jitter between frames.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterable

try:
    from PIL import Image, ImageSequence
except ImportError as error:
    print(
        "gif-to-ansi: Pillow is required. Install it with `python -m pip install Pillow`.",
        file=sys.stderr,
    )
    raise SystemExit(1) from error


RESET = "\x1b[0m"
CLEAR_HOME = "\x1b[2J\x1b[H"
CURSOR_HOME = "\x1b[H"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm"}


@dataclass(frozen=True)
class AnsiFrame:
    text: str
    delay_ms: int


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert an animated GIF or short video to truecolor ANSI terminal art."
    )
    parser.add_argument("input", type=Path, help="Path to the animated GIF or video.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Write an ANSI animation stream to this file instead of stdout.",
    )
    parser.add_argument(
        "--frames-dir",
        type=Path,
        help="Optional directory for individual fixed-size ANSI frame files.",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=80,
        help="Output width in terminal columns. Default: 80.",
    )
    parser.add_argument(
        "--fps",
        type=float,
        help=(
            "Override GIF frame timing, or choose the video sampling rate. "
            "Videos use their source FPS when omitted."
        ),
    )
    parser.add_argument(
        "--loop-count",
        type=int,
        default=1,
        help="How many loops to write/play. Use 0 for forever when --play is set. Default: 1.",
    )
    parser.add_argument(
        "--play",
        action="store_true",
        help="Play the ANSI animation in the current terminal using frame delays.",
    )
    parser.add_argument(
        "--white-is-space",
        action="store_true",
        help="Treat near-white pixels as transparent whitespace.",
    )
    parser.add_argument(
        "--white-threshold",
        type=int,
        default=238,
        help="RGB threshold used with --white-is-space. Default: 238.",
    )
    parser.add_argument(
        "--alpha-threshold",
        type=int,
        default=16,
        help="Alpha values at or below this threshold become whitespace. Default: 16.",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not include clear-screen control sequences between frames.",
    )
    return parser.parse_args()


def is_space_pixel(
    pixel: tuple[int, int, int, int],
    *,
    alpha_threshold: int,
    white_is_space: bool,
    white_threshold: int,
) -> bool:
    r, g, b, a = pixel
    if a <= alpha_threshold:
        return True
    return white_is_space and r >= white_threshold and g >= white_threshold and b >= white_threshold


def color(pixel: tuple[int, int, int, int], background: bool = False) -> str:
    r, g, b, _ = pixel
    channel = "48" if background else "38"
    return f"\x1b[{channel};2;{r};{g};{b}m"


def blend_over_black(pixel: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    r, g, b, a = pixel
    if a >= 255:
        return pixel
    alpha = a / 255
    return (round(r * alpha), round(g * alpha), round(b * alpha), 255)


def frame_to_ansi(
    image: Image.Image,
    *,
    width: int,
    alpha_threshold: int,
    white_is_space: bool,
    white_threshold: int,
) -> str:
    if width <= 0:
        raise ValueError("--width must be greater than zero")

    rgba = image.convert("RGBA")
    aspect = rgba.height / rgba.width
    terminal_rows = max(1, round(width * aspect * 0.5))
    sample_height = max(2, terminal_rows * 2)
    resized = rgba.resize((width, sample_height), Image.Resampling.NEAREST)

    lines: list[str] = []
    for y in range(0, sample_height, 2):
        cells: list[str] = []
        for x in range(width):
            top_raw = resized.getpixel((x, y))
            bottom_raw = resized.getpixel((x, min(y + 1, sample_height - 1)))
            top_is_space = is_space_pixel(
                top_raw,
                alpha_threshold=alpha_threshold,
                white_is_space=white_is_space,
                white_threshold=white_threshold,
            )
            bottom_is_space = is_space_pixel(
                bottom_raw,
                alpha_threshold=alpha_threshold,
                white_is_space=white_is_space,
                white_threshold=white_threshold,
            )
            top = blend_over_black(top_raw)
            bottom = blend_over_black(bottom_raw)

            if top_is_space and bottom_is_space:
                cells.append(" ")
            elif top_is_space:
                cells.append(f"{color(bottom)}▄{RESET}")
            elif bottom_is_space:
                cells.append(f"{color(top)}▀{RESET}")
            else:
                cells.append(f"{color(top)}{color(bottom, background=True)}▀{RESET}")

        # Intentionally do not rstrip: trailing spaces are part of the frame.
        lines.append("".join(cells) + RESET)

    return "\n".join(lines)


def iter_composited_frames(image: Image.Image) -> Iterable[tuple[Image.Image, int]]:
    """Yield GIF frames composited onto a stable transparent canvas."""
    canvas = Image.new("RGBA", image.size, (0, 0, 0, 0))

    for raw_frame in ImageSequence.Iterator(image):
        frame = raw_frame.convert("RGBA")
        previous = canvas.copy()
        canvas.alpha_composite(frame, (0, 0))

        delay_ms = int(raw_frame.info.get("duration", image.info.get("duration", 100)) or 100)
        yield canvas.copy(), max(10, delay_ms)

        disposal = getattr(raw_frame, "disposal_method", 0)
        if disposal == 2:
            canvas = Image.new("RGBA", image.size, (0, 0, 0, 0))
        elif disposal == 3:
            canvas = previous


def convert(args: argparse.Namespace) -> list[AnsiFrame]:
    if not args.input.exists():
        raise FileNotFoundError(f"Input file not found: {args.input}")
    if args.fps is not None and args.fps <= 0:
        raise ValueError("--fps must be greater than zero")

    if args.input.suffix.lower() in VIDEO_EXTENSIONS:
        return convert_video(args)
    return convert_gif(args)


def convert_gif(args: argparse.Namespace) -> list[AnsiFrame]:
    with Image.open(args.input) as image:
        frames: list[AnsiFrame] = []
        fixed_delay = round(1000 / args.fps) if args.fps else None
        for frame, gif_delay in iter_composited_frames(image):
            frames.append(
                AnsiFrame(
                    text=frame_to_ansi(
                        frame,
                        width=args.width,
                        alpha_threshold=args.alpha_threshold,
                        white_is_space=args.white_is_space,
                        white_threshold=args.white_threshold,
                    ),
                    delay_ms=fixed_delay or gif_delay,
                )
            )
    return frames


def convert_video(args: argparse.Namespace) -> list[AnsiFrame]:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError(
            "MP4/video conversion requires ffmpeg. Install ffmpeg or `python -m pip install imageio-ffmpeg`, then rerun this command."
        )

    fps = args.fps or probe_video_fps(ffmpeg, args.input)
    delay_ms = round(1000 / fps)

    with TemporaryDirectory(prefix="gif-to-ansi-") as temp_dir:
        frame_pattern = str(Path(temp_dir) / "frame-%06d.png")
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(args.input),
        ]
        if args.fps:
            command.extend(["-vf", f"fps={fps:g}"])
        command.append(frame_pattern)
        subprocess.run(command, check=True)

        frames: list[AnsiFrame] = []
        for frame_path in sorted(Path(temp_dir).glob("frame-*.png")):
            with Image.open(frame_path) as frame:
                frames.append(
                    AnsiFrame(
                        text=frame_to_ansi(
                            frame,
                            width=args.width,
                            alpha_threshold=args.alpha_threshold,
                            white_is_space=args.white_is_space,
                            white_threshold=args.white_threshold,
                        ),
                        delay_ms=delay_ms,
                    )
                )
        return frames


def probe_video_fps(ffmpeg: str, input_path: Path) -> float:
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(input_path)],
        capture_output=True,
        text=True,
    )
    output = f"{result.stdout}\n{result.stderr}"
    match = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s+fps\b", output)
    if not match:
        match = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s+tbr\b", output)
    if not match:
        raise RuntimeError("Could not determine video FPS from source. Rerun with --fps.")

    fps = float(match.group(1))
    if fps <= 0:
        raise RuntimeError("Video FPS must be greater than zero. Rerun with --fps.")
    return fps


def find_ffmpeg() -> str | None:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    try:
        import imageio_ffmpeg
    except ImportError:
        return None
    return imageio_ffmpeg.get_ffmpeg_exe()


def write_frames(frames: list[AnsiFrame], frames_dir: Path) -> None:
    frames_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    digits = max(3, len(str(len(frames))))
    for index, frame in enumerate(frames, start=1):
        file_name = f"{index:0{digits}d}.txt"
        (frames_dir / file_name).write_text(frame.text + "\n", encoding="utf-8")
        manifest.append({"file": file_name, "delayMs": frame.delay_ms})
    (frames_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


def build_stream(frames: list[AnsiFrame], *, loop_count: int, clear: bool) -> str:
    loops = max(1, loop_count)
    chunks: list[str] = [HIDE_CURSOR]
    for _ in range(loops):
        for frame in frames:
            chunks.append(CLEAR_HOME if clear else CURSOR_HOME)
            chunks.append(frame.text)
            chunks.append("\n")
    chunks.append(SHOW_CURSOR)
    return "".join(chunks)


def play(frames: list[AnsiFrame], *, loop_count: int, clear: bool) -> None:
    loops_done = 0
    sys.stdout.write(HIDE_CURSOR)
    try:
        while loop_count == 0 or loops_done < loop_count:
            for frame in frames:
                sys.stdout.write(CLEAR_HOME if clear else CURSOR_HOME)
                sys.stdout.write(frame.text)
                sys.stdout.write("\n")
                sys.stdout.flush()
                time.sleep(frame.delay_ms / 1000)
            loops_done += 1
    finally:
        sys.stdout.write(SHOW_CURSOR + RESET + "\n")
        sys.stdout.flush()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args()
    try:
        frames = convert(args)
        if not frames:
            raise ValueError(f"No frames found in GIF: {args.input}")

        if args.frames_dir:
            write_frames(frames, args.frames_dir)

        if args.play:
            play(frames, loop_count=args.loop_count, clear=not args.no_clear)
        elif args.frames_dir and not args.output:
            return 0
        else:
            stream = build_stream(frames, loop_count=args.loop_count, clear=not args.no_clear)
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(stream, encoding="utf-8")
            else:
                sys.stdout.write(stream)

        return 0
    except Exception as error:
        print(f"gif-to-ansi: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
