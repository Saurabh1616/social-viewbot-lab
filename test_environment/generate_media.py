"""Regenerate the mock platform's clips with FFmpeg's built-in sources.

The output is committed, so this is only needed to change the clips:

    python -m test_environment.generate_media
"""

import subprocess
from pathlib import Path

from test_environment.catalog import VIDEOS

OUT = Path(__file__).parent / "media"
TALL, WIDE = "360x640", "640x360"
SOURCES = {
    "reel-spiral": f"gradients=s={TALL}:r=24:nb_colors=5:c0=0x10243f:c1=0x2f7fd6:c2=0xf2b84b:c3=0xd8483e:c4=0x2b1642:type=spiral:speed=0.02:seed=4",
    "reel-cells": "life=s=90x160:r=12:mold=12:ratio=0.32:death_color=0x15303a:life_color=0xf4e3b2:mold_color=0x2d6e70:seed=11,scale=360:640:flags=neighbor",
    "reel-orbit": f"gradients=s={TALL}:r=24:nb_colors=4:c0=0xf06a4d:c1=0x6b1d4f:c2=0x13294b:c3=0x48b8a0:type=circular:speed=0.015:seed=9",
    "video-mandelbrot": f"mandelbrot=s={WIDE}:r=24:maxiter=400:end_scale=0.002:end_pts=900:inner=black,gblur=sigma=1.2",
    "video-life": "life=s=160x90:r=12:mold=16:ratio=0.28:death_color=0x1c1f3a:life_color=0xffd8a8:mold_color=0x5b4b8a:seed=23,scale=640:360:flags=neighbor",
    "video-gradient": f"gradients=s={WIDE}:r=24:nb_colors=4:c0=0x0f3d3e:c1=0xe2d784:c2=0xc84b31:c3=0x161616:type=linear:speed=0.012:seed=2",
}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for video in VIDEOS.values():
        target = OUT / f"{video.id}.webm"
        base = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
        subprocess.run(
            [*base, "-f", "lavfi", "-i", SOURCES[video.id], "-t", str(video.duration_s),
             "-an", "-c:v", "libvpx-vp9", "-b:v", "320k", "-maxrate", "420k", "-bufsize", "900k", "-crf", "42", "-g", "48",
             "-row-mt", "1", "-cpu-used", "5", "-pix_fmt", "yuv420p", str(target)],
            check=True,
        )
        subprocess.run([*base, "-ss", "5", "-i", str(target), "-frames:v", "1", "-q:v", "6",
                        str(target.with_suffix(".jpg"))], check=True)
        print(f"{target.name}: {target.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
