"""Finishing pass over the edited video: cut effects, viewfinder, alarm pulse, progress bar.

    python tools/video/finish_pass.py --in media/video/AURORA_demo.mp4 --out media/video/AURORA_demo_final.mp4

Cut times are recomputed from the edit plan in edit_final.py, so the effects
land exactly on the transitions.
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import edit_final as E  # noqa: E402

FPS = 30


def timeline(skip):
    with open(os.path.join(E.ROOT, "media/raw/frames/main/DONE"), encoding="utf-8") as f:
        segs = {s["name"]: s for s in json.load(f)["segments"] if s["end"] > s["start"]}
    for name, keep in E.TRIM.items():
        if name in segs:
            segs[name]["end"] = min(segs[name]["end"], segs[name]["start"] + int(keep * FPS))
    plan = [p for p in E.PLAN if (p[0] != "seg" or p[1] in segs) and p[1] not in skip]
    out, t = [], 0.0
    for p in plan:
        dur = p[2]
        if p[0] == "seg":
            s = segs[p[1]]
            raw = (s["end"] - s["start"]) / FPS
            dur = min(dur, raw / max(1.0, raw / dur))
        out.append({"kind": p[0], "name": p[1], "title": p[4], "start": t, "dur": dur})
        t += dur - E.FADE
    total = t + E.FADE
    return out, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", default="media/video/AURORA_demo.mp4")
    ap.add_argument("--out", default="media/video/AURORA_demo_final.mp4")
    ap.add_argument("--skip", default="rack,door")
    a = ap.parse_args()
    clips, total = timeline(set(a.skip.split(",")))
    cuts = [c["start"] + E.FADE / 2 for c in clips[1:]]
    f = []
    # 1) cut effects: whip blur + RGB split + white flash, 0.22 s centred on each transition
    for c in cuts:
        w0, w1 = c - 0.11, c + 0.11
        en = f"between(t\\,{w0:.3f}\\,{w1:.3f})"
        f.append(f"dblur=angle=0:radius=28:enable='{en}'")
        f.append(f"rgbashift=rh=-14:bh=14:rv=3:bv=-3:enable='{en}'")
        f.append(f"eq=brightness=0.18:contrast=1.15:enable='between(t\\,{c - 0.04:.3f}\\,{c + 0.05:.3f})'")
    # 2) viewfinder on the 3D shots: corner brackets, REC dot, timecode
    for c in clips:
        if c["kind"] != "seg":
            continue
        en = f"between(t\\,{c['start'] + 0.25:.3f}\\,{c['start'] + c['dur'] - 0.3:.3f})"
        for x, y, w, h in ((40, 30, 70, 3), (40, 30, 3, 70), (1810, 30, 70, 3), (1877, 30, 3, 70),
                           (40, 1047, 70, 3), (40, 980, 3, 70), (1810, 1047, 70, 3), (1877, 980, 3, 70)):
            f.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=white@0.55:t=fill:enable='{en}'")
        f.append(f"drawbox=x=1612:y=84:w=14:h=14:color=0xff3b3b@0.95:t=fill:"
                 f"enable='{en}*lt(mod(t\\,1)\\,0.6)'")
        f.append(f"drawtext=fontfile='{E.BOLD}':text='REC  %{{pts\\:hms}}':x=1636:y=80:fontsize=22:"
                 f"fontcolor=white@0.8:enable='{en}'")
    # 3) alarm pulse during the emergency stop shot
    for c in clips:
        if c["name"] == "estop":
            a0 = c["start"] + 1.4
            en = f"between(t\\,{a0:.3f}\\,{a0 + 5.6:.3f})"
            f.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=red@0.10:t=fill:enable='{en}*lt(mod(t\\,0.8)\\,0.4)'")
            f.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=red@0.85:t=16:enable='{en}*lt(mod(t\\,0.8)\\,0.4)'")
    # 4) progress bar with chapter ticks
    f.append("drawbox=x=0:y=ih-5:w=iw:h=5:color=white@0.12:t=fill")
    f.append(f"drawbox=x=0:y=ih-5:w=iw*t/{total:.3f}:h=5:color=0x19b6ff@0.95:t=fill")
    for c in clips[1:]:
        x = int(1920 * c["start"] / total)
        f.append(f"drawbox=x={x}:y=ih-9:w=2:h=9:color=white@0.5:t=fill")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(E.ROOT, a.src), "-vf", ",".join(f),
           "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy",
           "-movflags", "+faststart", os.path.join(E.ROOT, a.out)]
    subprocess.run(cmd, check=True)
    print(f"written {a.out} ({total:.1f} s, {len(cuts)} cuts)")


if __name__ == "__main__":
    main()
