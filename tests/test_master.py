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


def test_declared_end_hold_is_accepted(tmp_path):
    """A still end card that runs to the last frame (freezedetect gives no end mark) passes when it is declared as a hold."""
    from lcstudio.qa import run_qa
    v = tmp_path / "end-hold.mp4"
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=108x192:r=30:d=1",
                    "-f", "lavfi", "-i", "color=c=white:s=108x192:r=30:d=2", "-filter_complex", "[0][1]concat=n=2:v=1",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", str(v)], check=True)
    bad = run_qa(v, tmp_path / "qa1", expect_frames=90)["checks"]["freezes"]
    ok = run_qa(v, tmp_path / "qa2", expect_frames=90, holds=[(1.0, 3.0)])["checks"]["freezes"]
    assert not bad["pass"] and ok["pass"]


def test_inspect_without_expected_frames_is_not_a_failure(tmp_path):
    from lcstudio.qa import run_qa
    v = tmp_path / "any.mp4"; _clip(v, "yuv420p")
    c = run_qa(v, tmp_path / "qa", expect_frames=0)["checks"]
    assert c["frame_count"]["pass"] and "no expected count" in c["frame_count"]["detail"]
    assert c["duration"]["pass"]
