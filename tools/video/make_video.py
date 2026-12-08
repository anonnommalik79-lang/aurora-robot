"""Assemble the AURORA demo video from recorded simulation footage.

    python3 tools/video/make_video.py --config tools/video/storyboard.yaml --out media/video/aurora_demo.mp4

Each storyboard segment is rendered to 1920x1080 / 30 fps (frames folder,
video file or still image with a slow push-in), gets a lower-third caption
and a Kazakh subtitle, and the segments are joined with cross-fades.
Requires ffmpeg with libfreetype (drawtext) and PyYAML.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

import yaml

W, H, FPS = 1920, 1080, 30
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/segoeui.ttf",
         "/mnt/c/Windows/Fonts/segoeui.ttf"]
FONTS_BOLD = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/segoeuib.ttf",
              "/mnt/c/Windows/Fonts/segoeuib.ttf"]


def first(paths):
    for p in paths:
        if os.path.exists(p):
            return p
    sys.exit("no usable font found")


def esc(text):
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")


def fontarg(path):
    return path.replace("\\", "/").replace(":", "\\:")


def segment_cmd(seg, out, font, bold, root):
    dur = float(seg["duration"])
    src = os.path.join(root, seg["source"])
    if os.path.isdir(src):
        inp = ["-framerate", str(seg.get("fps", FPS)), "-i", os.path.join(src, "frame_%05d.png")]
        base = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}"
    elif src.lower().endswith((".png", ".jpg", ".jpeg")):
        inp = ["-loop", "1", "-i", src]
        frames = int(dur * FPS)
        base = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
                f"zoompan=z='min(1.0+0.0007*on,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}")
    else:
        inp = ["-ss", str(seg.get("start", 0)), "-i", src]
        speed = float(seg.get("speed", 1.0))
        base = f"setpts=PTS/{speed},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}"
    vf = [base]
    if seg.get("tag"):
        vf.append(f"drawbox=x=60:y=60:w=14:h=60:color=0x19b6ff@1:t=fill")
        vf.append(f"drawtext=fontfile='{fontarg(bold)}':text='{esc(seg['tag'])}':x=90:y=62:fontsize=34:fontcolor=white:"
                  f"shadowcolor=black@0.6:shadowx=2:shadowy=2")
        if seg.get("tag_sub"):
            vf.append(f"drawtext=fontfile='{fontarg(font)}':text='{esc(seg['tag_sub'])}':x=92:y=102:fontsize=22:"
                      f"fontcolor=0x9fd8ff:shadowcolor=black@0.6:shadowx=2:shadowy=2")
    if seg.get("title"):
        vf.append(f"drawtext=fontfile='{fontarg(bold)}':text='{esc(seg['title'])}':x=(w-text_w)/2:y=h*0.40:fontsize=96:"
                  f"fontcolor=white:alpha='min(1,t/1.2)':shadowcolor=0x19b6ff@0.5:shadowx=0:shadowy=0")
        if seg.get("subtitle_title"):
            vf.append(f"drawtext=fontfile='{fontarg(font)}':text='{esc(seg['subtitle_title'])}':x=(w-text_w)/2:y=h*0.40+120:"
                      f"fontsize=34:fontcolor=0x9fd8ff:alpha='min(1,max(0,(t-0.6)/1.2))'")
    if seg.get("kz"):
        vf.append("drawbox=x=0:y=h-150:w=w:h=150:color=black@0.45:t=fill")
        vf.append(f"drawtext=fontfile='{fontarg(font)}':text='{esc(seg['kz'])}':x=(w-text_w)/2:y=h-110:fontsize=40:"
                  f"fontcolor=white:borderw=2:bordercolor=black@0.7")
    if seg.get("note"):
        vf.append(f"drawtext=fontfile='{fontarg(font)}':text='{esc(seg['note'])}':x=w-text_w-40:y=40:fontsize=20:"
                  f"fontcolor=white@0.75")
    return ["ffmpeg", "-y", "-loglevel", "error", *inp, "-t", f"{dur}", "-vf", ",".join(vf), "-an",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), out]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fade", type=float, default=0.6)
    args = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found")
    root = os.path.dirname(os.path.abspath(args.config))
    with open(args.config, encoding="utf-8") as f:
        board = yaml.safe_load(f)
    root = os.path.abspath(os.path.join(root, board.get("root", ".")))
    font, bold = first(FONTS), first(FONTS_BOLD)
    tmp = tempfile.mkdtemp(prefix="aurora_video_")
    parts, durs = [], []
    for i, seg in enumerate(board["segments"]):
        out = os.path.join(tmp, f"seg_{i:02d}.mp4")
        print(f"[{i + 1}/{len(board['segments'])}] {seg.get('tag') or seg.get('title') or seg['source']}")
        subprocess.run(segment_cmd(seg, out, font, bold, root), check=True)
        parts.append(out)
        durs.append(float(seg["duration"]))
    # cross-fade chain
    inputs, filt, last, offset = [], [], "0:v", 0.0
    for p in parts:
        inputs += ["-i", p]
    for i in range(1, len(parts)):
        offset += durs[i - 1] - args.fade
        label = f"v{i}"
        filt.append(f"[{last}][{i}:v]xfade=transition=fade:duration={args.fade}:offset={offset:.3f}[{label}]")
        last = label
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs]
    if filt:
        cmd += ["-filter_complex", ";".join(filt), "-map", f"[{last}]"]
    music = board.get("music")
    if music and os.path.exists(os.path.join(root, music)):
        cmd += ["-i", os.path.join(root, music), "-map", f"{len(parts)}:a", "-shortest", "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-movflags", "+faststart", args.out]
    subprocess.run(cmd, check=True)
    total = sum(durs) - args.fade * (len(durs) - 1)
    print(f"written {args.out} ({total:.1f} s)")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
