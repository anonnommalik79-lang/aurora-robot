"""Final edit of the AURORA demo video (~2 min, 1920x1080, 30 fps, stereo).

    python tools/video/edit_final.py --out media/video/AURORA_demo.mp4

Look: teal/orange grade, highlight glow, vignette, film grain, punch-in zoom at
every cut, motion blur on sped-up shots, animated lower thirds, scenario tags,
Kazakh subtitles and varied transitions. Sound: synthesised ambient score
(make_music.py) plus synthesised whooshes, riser, impact hits and the E-STOP
alarm, placed on the cut points computed here.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import wave

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
W, H, FPS, SR = 1920, 1080, 30, 44100
WIN = os.name == "nt"
BOLD = "C\\:/Windows/Fonts/bahnschrift.ttf" if WIN else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REG = "C\\:/Windows/Fonts/segoeui.ttf" if WIN else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FADE = 0.42
TRIM = {"finale": 4.0, "home": 4.5}

# kind, source, seconds, scenario tag, title, subtitle, kazakh, transition into next, sfx at start
PLAN = [
    ("card", "media/concept/11_video_intro_bg.jpg", 6.0, "", "PROJECT AURORA",
     "Автономный робот-доставщик · ROS 2 Jazzy · Nav2 · Gazebo Harmonic",
     "Ақылды қоймаға арналған автономды жеткізу роботы", "circleopen", "riser"),
    ("dash", "media/raw/dash2", 14.0, "ПАНЕЛЬ ОПЕРАТОРА", "AURORA CONTROL",
     "маршрут RACK A → DISPATCH 2 · телеметрия · журнал · ҚАЗ / РУС / ENG",
     "Оператор тапсырысты басқару панелінен береді", "zoomin", "hit"),
    ("seg", "establish", 8.0, "", "УМНЫЙ СКЛАД W1", "30 × 20 м · стеллажи · автоматические двери · док-станция",
     "Ақылды қойма: сөрелер, автоматты есіктер, зарядтау станциясы", "smoothleft", "whoosh"),
    ("seg", "reveal", 7.0, "", "AURORA-01", "LiDAR 360° · стереокамера · ToF-датчики · E-STOP",
     "AURORA-01: лидар, камера, қашықтық датчиктері", "fadewhite", "whoosh"),
    ("seg", "depart", 10.0, "СЦЕНАРИЙ A · NORMAL DELIVERY", "ЗАКАЗ ПРИНЯТ", "RACK C → DISPATCH 1 → база · маршрут строится сам",
     "Робот тапсырысты алып, маршрутты өзі есептейді", "pixelize", "hit"),
    ("seg", "fpv", 4.0, "", "КАМЕРА РОБОТА", "вид от первого лица",
     "Роботтың борттық камерасы", "slideleft", "whoosh"),
    ("seg", "obstacle", 14.0, "СЦЕНАРИЙ B · DYNAMIC OBSTACLE", "ПРЕПЯТСТВИЕ НА МАРШРУТЕ",
     "лидар видит тележку → поле предупреждения → торможение",
     "Лидар кедергіні көрді — робот баяулап, тоқтады", "radial", "hit"),
    ("seg", "reroute", 8.0, "СЦЕНАРИЙ B", "ПЕРЕСТРОЕНИЕ МАРШРУТА", "планировщик находит соседний проход",
     "Маршрут басқа өтпе жол арқылы қайта құрылды", "wipeleft", "whoosh"),
    ("seg", "to_rack", 3.0, "", "НАВИГАЦИЯ", "плавный разгон, торможение и повороты",
     "Робот қоймада өздігінен қозғалады", "smoothright", "whoosh"),
    ("seg", "rack", 5.5, "", "ПОГРУЗКА · RACK C", "остановка на станции",
     "Сөреде жүк тиеу", "zoomin", "whoosh"),
    ("seg", "to_door", 3.0, "", "К ЗОНЕ ОТГРУЗКИ", "", "Жөнелту аймағына бара жатыр", "hblur", "whoosh"),
    ("seg", "door", 7.0, "", "АВТОМАТИЧЕСКАЯ ДВЕРЬ", "открывается при приближении робота",
     "Есік робот жақындағанда ашылады", "circlecrop", "whoosh"),
    ("seg", "dispatch", 6.0, "СЦЕНАРИЙ A", "ДОСТАВКА ВЫПОЛНЕНА", "DISPATCH 1 · заказ закрыт · робот возвращается",
     "Жеткізу сәтті аяқталды", "fadewhite", "hit"),
    ("seg", "estop", 11.0, "СЦЕНАРИЙ D · EMERGENCY STOP", "АВАРИЙНЫЙ СТОП",
     "мгновенная остановка · движение заблокировано до безопасного сброса",
     "Апаттық тоқтату: қауіпсіз қалпына келтірілгенге дейін қозғалыс бұғатталады", "pixelize", "alarm"),
    ("seg", "home", 4.5, "", "ВОЗВРАТ НА БАЗУ", "после сброса и подтверждения оператора",
     "Оператор растағаннан кейін робот базаға қайтады", "slideup", "whoosh"),
    ("seg", "finale", 4.0, "", "ЗАРЯДКА", "робот встал на индукционную площадку",
     "Робот зарядтау станциясында", "fade", "whoosh"),
    ("card", "media/concept/12_video_outro_bg.jpg", 9.0, "", "AURORA-01",
     "безопасно · автономно · готово к работе", "ROS 2 Jazzy · Nav2 · Gazebo Harmonic · Python", None, "hit"),
]


def esc(t):
    return (t.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace("%", "\\%")
            .replace(",", "\\,").replace(";", "\\;"))


def compose_card(bg_path, out):
    """Title card background (3840x2160) with the AURORA emblem, black keyed out."""
    from PIL import Image
    bg = Image.open(bg_path).convert("RGB")
    s = max(2 * W / bg.width, 2 * H / bg.height)
    bg = bg.resize((int(bg.width * s + 1), int(bg.height * s + 1)), Image.LANCZOS)
    bg = bg.crop(((bg.width - 2 * W) // 2, (bg.height - 2 * H) // 2, (bg.width + 2 * W) // 2, (bg.height + 2 * H) // 2))
    logo = Image.open(os.path.join(ROOT, "media/concept/13_logo_emblem.png")).convert("RGB")
    lw = 420
    logo = logo.resize((lw, int(logo.height * lw / logo.width)), Image.LANCZOS)
    arr = np.asarray(logo).astype(np.float32)
    alpha = np.clip((arr.max(axis=2) - 40) * 2.2, 0, 255).astype(np.uint8)
    rgba = Image.fromarray(np.dstack([np.asarray(logo), alpha]), "RGBA")
    bg.paste(rgba, ((2 * W - lw) // 2, int(2 * H * 0.36) - rgba.height - 60), rgba)
    bg.save(out)
    return out


def overlays(tag, title, sub, kz, dur, kind):
    """Animated lower third (slides in from the left), scenario tag and subtitles."""
    alpha = f"if(lt(t\\,0.3)\\,t/0.3\\,if(gt(t\\,{dur - 0.35:.2f})\\,({dur:.2f}-t)/0.35\\,1))"
    k = "(1-min(1\\,t/0.45))"
    slide = f"{k}*{k}*{k}"
    f = []
    if kind == "card":
        f.append(f"drawtext=fontfile='{BOLD}':text='{esc(title)}':x=(w-text_w)/2:y=h*0.36+60*{slide}:fontsize=118:"
                 f"fontcolor=white:alpha='{alpha}':shadowcolor=0x19b6ff@0.7:shadowx=0:shadowy=0")
        f.append(f"drawbox=x=(iw-520*min(1\\,t/0.8))/2:y=ih*0.36+150:w=520*min(1\\,t/0.8):h=3:color=0x19b6ff@0.95:t=fill")
        f.append(f"drawtext=fontfile='{REG}':text='{esc(sub)}':x=(w-text_w)/2:y=h*0.36+176:fontsize=36:fontcolor=0xcfeaff:alpha='{alpha}'")
        if kz:
            f.append(f"drawtext=fontfile='{REG}':text='{esc(kz)}':x=(w-text_w)/2:y=h*0.36+232:fontsize=30:"
                     f"fontcolor=white@0.85:alpha='{alpha}'")
        return f
    x0 = f"(56-900*{slide})"
    if tag:
        col = "0xff3b3b" if "D ·" in tag else "0x19b6ff"
        f.append(f"drawbox=x={x0}:y=40:w={24 + 15 * len(tag)}:h=34:color={col}@0.92:t=fill")
        f.append(f"drawtext=fontfile='{BOLD}':text='{esc(tag)}':x={x0}+12:y=45:fontsize=24:fontcolor=white")
    ty = 90 if tag else 52
    f.append(f"drawbox=x={x0}:y={ty}:w=8:h={78 if sub else 54}:color=0x19b6ff@1:t=fill")
    f.append(f"drawtext=fontfile='{BOLD}':text='{esc(title)}':x={x0}+24:y={ty - 2}:fontsize=50:fontcolor=white:"
             f"alpha='{alpha}':shadowcolor=black@0.75:shadowx=2:shadowy=2")
    if sub:
        f.append(f"drawtext=fontfile='{REG}':text='{esc(sub)}':x={x0}+26:y={ty + 54}:fontsize=27:fontcolor=0xd6eeff:"
                 f"alpha='{alpha}':shadowcolor=black@0.75:shadowx=2:shadowy=2")
    if kz:
        cx = "(w-text_w)/2" if kind == "dash" else "1284-text_w/2"
        f.append(f"drawtext=fontfile='{REG}':text='{esc(kz)}':x={cx}:y=h-96:fontsize=34:fontcolor=white:alpha='{alpha}':"
                 f"box=1:boxcolor=black@0.5:boxborderw=14")
    return f


GRADE = ("eq=contrast=1.08:saturation=1.18:gamma=0.97,"
         "colorbalance=rs=-0.04:bs=0.05:rh=0.05:gh=0.01:bh=-0.04,"
         "split[g0][g1];[g1]gblur=sigma=16,eq=brightness=-0.08[g2];[g0][g2]blend=all_mode=screen:all_opacity=0.22,"
         "vignette=angle=PI/5,noise=alls=5:allf=t")
PUNCH = "zoompan=z='1+0.07*exp(-on/7)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=30"


def render(step, out, segs):
    kind, src, dur, tag, title, sub, kz, _, _ = step
    vf = []
    if kind == "card":
        card = compose_card(os.path.join(ROOT, src), out + ".png")
        inp = ["-loop", "1", "-i", card]
        frames = int(dur * FPS)
        vf.append(f"zoompan=z='1.0+0.0011*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},"
                  f"eq=brightness=-0.07:saturation=1.15,vignette=angle=PI/4,noise=alls=4:allf=t")
    elif kind == "dash":
        inp = ["-f", "concat", "-safe", "0", "-i", os.path.join(ROOT, src, "frames.txt")]
        vf.append(f"fps={FPS},scale={W}:{H},{PUNCH},eq=contrast=1.05:saturation=1.1,vignette=angle=PI/6")
    else:
        s = segs[src]
        n = s["end"] - s["start"]
        raw = n / FPS
        speed = max(1.0, raw / dur)
        dur = min(dur, raw / speed)
        inp = ["-framerate", str(FPS), "-start_number", str(s["start"]),
               "-i", os.path.join(ROOT, "media/raw/frames/main/frame_%05d.jpg"), "-frames:v", str(n)]
        if speed > 1.6:
            vf.append("tmix=frames=3:weights='1 2 1'")
        vf.append(f"setpts=PTS/{speed:.4f},fps={FPS},{PUNCH},{GRADE}")
        if speed > 1.6:
            vf.append(f"drawtext=fontfile='{BOLD}':text='×{speed:.0f}':x=w-130:y=h-84:fontsize=36:fontcolor=white@0.75")
    vf += overlays(tag, title, sub, kz, dur, kind)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inp, "-t", f"{dur:.3f}", "-vf", ",".join(vf), "-an",
           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS), out]
    subprocess.run(cmd, check=True)
    return dur


# ------------------------------------------------------------------ sound design
def sfx(kind, rng):
    if kind == "whoosh":
        n = int(0.7 * SR)
        t = np.arange(n) / SR
        noise = rng.standard_normal(n)
        cut = 0.02 + 0.35 * np.sin(np.pi * t / 0.7) ** 2
        lp = np.zeros(n)
        acc = 0.0
        for i in range(n):
            acc += cut[i] * (noise[i] - acc)
            lp[i] = acc
        env = np.sin(np.pi * t / 0.7) ** 2
        return np.stack([lp * env * (1 - 0.6 * t / 0.7), lp * env * (0.4 + 0.6 * t / 0.7)], 1)
    if kind == "hit":
        n = int(1.6 * SR)
        t = np.arange(n) / SR
        m = np.sin(2 * np.pi * (55 - 20 * t) * t) * np.exp(-t * 3.2) + rng.standard_normal(n) * np.exp(-t * 60) * 0.4
        return np.stack([m, m], 1) * 0.9
    if kind == "riser":
        n = int(3.2 * SR)
        t = np.arange(n) / SR
        noise = np.convolve(rng.standard_normal(n), np.ones(8) / 8, "same")
        m = (noise * 0.35 + np.sin(2 * np.pi * (120 + 380 * (t / 3.2) ** 2) * t) * 0.25) * (t / 3.2) ** 2
        return np.stack([m, m], 1) * 0.7
    if kind == "alarm":
        n = int(2.4 * SR)
        t = np.arange(n) / SR
        f = np.where((t * 2.5).astype(int) % 2 == 0, 880, 660)
        m = np.sign(np.sin(2 * np.pi * f * t)) * 0.18 * (np.sin(np.pi * (t * 2.5 % 1)) > 0.2)
        m = np.convolve(m, np.ones(20) / 20, "same")
        return np.stack([m, m], 1)
    return np.zeros((1, 2))


def build_audio(starts, kinds, total, out):
    rng = np.random.default_rng(7)
    with wave.open(os.path.join(ROOT, "media/raw/music.wav")) as w:
        music = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2).astype(np.float32) / 32767
    n = int(total * SR)
    mix = np.zeros((n, 2), np.float32)
    m = music[:n]
    mix[: len(m)] += m * 0.75
    gains = {"whoosh": 0.45, "hit": 0.55, "riser": 0.5, "alarm": 0.35}
    offsets = {"whoosh": -0.35, "riser": -0.2, "hit": 0.0, "alarm": 1.45}
    for st, k in zip(starts, kinds):
        if not k:
            continue
        s = sfx(k, rng)
        i0 = max(0, int((st + offsets[k]) * SR))
        i1 = min(n, i0 + len(s))
        mix[i0:i1] += s[: i1 - i0] * gains[k]
    t = np.arange(n) / SR
    mix *= (np.minimum(1, t / 1.5) * np.minimum(1, (total - t) / 3.5))[:, None]
    mix /= max(1.0, float(np.abs(mix).max()) / 0.95)
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="media/video/AURORA_demo.mp4")
    ap.add_argument("--skip", default="")
    a = ap.parse_args()
    skip = set(x for x in a.skip.split(",") if x)
    with open(os.path.join(ROOT, "media/raw/frames/main/DONE"), encoding="utf-8") as f:
        segs = {s["name"]: s for s in json.load(f)["segments"] if s["end"] > s["start"]}
    for name, keep in TRIM.items():          # use only the first `keep` seconds of these shots
        if name in segs:
            segs[name]["end"] = min(segs[name]["end"], segs[name]["start"] + int(keep * FPS))
    plan = [p for p in PLAN if (p[0] != "seg" or p[1] in segs) and p[1] not in skip]
    tmp = tempfile.mkdtemp(prefix="aurora_edit_")
    clips, durs = [], []
    for i, step in enumerate(plan):
        out = os.path.join(tmp, f"c{i:02d}.mp4")
        d = render(step, out, segs)
        print(f"[{i + 1:02d}/{len(plan)}] {step[4]:<26} {d:5.1f} s", flush=True)
        clips.append(out)
        durs.append(d)
    inputs, filt, last, offset = [], [], "0:v", 0.0
    starts = [0.0]
    for c in clips:
        inputs += ["-i", c]
    for i in range(1, len(clips)):
        offset += durs[i - 1] - FADE
        starts.append(offset)
        filt.append(f"[{last}][{i}:v]xfade=transition={plan[i - 1][7] or 'fade'}:duration={FADE}:offset={offset:.3f}[v{i}]")
        last = f"v{i}"
    total = sum(durs) - FADE * (len(durs) - 1)
    audio = os.path.join(tmp, "mix.wav")
    build_audio(starts, [p[8] for p in plan], total, audio)
    out = os.path.join(ROOT, a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-i", audio, "-filter_complex", ";".join(filt),
           "-map", f"[{last}]", "-map", f"{len(clips)}:a", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
           "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    print(f"written {out}: {total:.1f} s", flush=True)
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
