"""Mastering hands platforms limited-range yuv420p even when a render comes out full-range (yuvj420p)."""
import subprocess
from lcstudio.master import pix_fmt, standard_picture
from lcstudio.paths import tool


def _clip(path, fmt):
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=108x192:r=30:d=0.5", "-pix_fmt", fmt,
                    "-c:v", "libx264", str(path)], check=True)


def test_full_range_render_is_converted(tmp_path):
    src = tmp_path / "full.mp4"; _clip(src, "yuvj420p")
    assert pix_fmt(src) == "yuvj420p"
    out, note = standard_picture(src, tmp_path / "master.mp4")
    assert out != src and pix_fmt(out) == "yuv420p" and "converted" in note


def test_standard_render_is_copied(tmp_path):
    src = tmp_path / "std.mp4"; _clip(src, "yuv420p")
    out, note = standard_picture(src, tmp_path / "master.mp4")
    assert out == src and "copied" in note
