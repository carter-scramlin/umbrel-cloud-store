import io, os, shutil, subprocess, time
from pathlib import Path
import httpx
from PIL import Image, ImageOps
from printer import address
from engine import need


def camera_url(ip, port=8080, path="/?action=stream"):
    need(
        1 <= port <= 65535
        and path.startswith("/")
        and not path.startswith("//")
        and len(path) < 250,
        "Invalid camera port or path",
    )
    return "http://" + address(ip) + ":" + str(port) + path


def frames(url):
    """One bounded JPEG/MJPEG connection. Never follow camera redirects."""
    raw = bytearray()
    with httpx.stream("GET", url, timeout=6, trust_env=False) as r:
        r.raise_for_status()
        for data in r.iter_bytes():
            raw.extend(data)
            if len(raw) > 4000000:
                raise ValueError()
            while True:
                a = raw.find(b"\xff\xd8")
                b = raw.find(b"\xff\xd9", max(0, a))
                if a < 0 or b < 0:
                    break
                image = bytes(raw[a : b + 2])
                del raw[: b + 2]
                yield image


class Camera:
    def __init__(self):
        self.url = ""
        self.latest = (0, None)
        self.score = None
        self.session = None
        self.label = "Disabled"

    def capture(self):
        fps = 1 / int(os.getenv("CAM_FPS", "5"))
        while True:
            url = self.url
            if url:
                try:
                    for raw in frames(url):
                        if url != self.url:
                            break
                        if time.monotonic() - self.latest[0] < fps:
                            continue
                        with Image.open(io.BytesIO(raw)) as im:
                            if im.format != "JPEG" or im.width * im.height > 8500000:
                                continue
                            im.verify()
                        self.latest = (time.monotonic(), raw)
                except Exception:
                    time.sleep(2)
            time.sleep(0.35)

    def frame(self):
        stamp, raw = self.latest
        if self.url and time.monotonic() - stamp < 7:
            return raw

    def predict(self, raw):
        import onnxruntime as ort, numpy as np

        if self.session is None:
            opt = ort.SessionOptions()
            opt.intra_op_num_threads = int(os.getenv("ORT_THREADS", "1"))
            opt.inter_op_num_threads = 1
            self.session = ort.InferenceSession(
                str(Path(__file__).with_name("failure.onnx")),
                opt,
                providers=["CPUExecutionProvider"],
            )
        with Image.open(io.BytesIO(raw)) as im:
            rgb = ImageOps.fit(
                im.convert("RGB"), (256, 256), method=Image.Resampling.BILINEAR
            )
            arr = np.asarray(rgb, dtype=np.float32)
        if arr.std() < 6 or arr.mean() < 12 or arr.mean() > 246:
            return None
        x = np.ascontiguousarray(arr[:, :, ::-1].transpose(2, 0, 1)[None] / 255.0)
        logits = self.session.run(None, {self.session.get_inputs()[0].name: x})[0][0]
        p = np.exp(logits - logits.max())
        return round(float(p[1] / p.sum()), 4)


def encode(folder):
    import imageio_ffmpeg

    binary = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    tmp = folder / "partial.mp4"
    subprocess.run(
        [
            binary,
            "-loglevel",
            "error",
            "-y",
            "-nostdin",
            "-framerate",
            "25",
            "-i",
            str(folder / "%08d.jpg"),
            "-vf",
            "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-threads",
            "1",
            "-c:v",
            "libx264",
            "-crf",
            "23",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(tmp),
        ],
        check=True,
        timeout=3600,
    )
    need(tmp.stat().st_size > 500, "Encoder produced empty file")
    tmp.replace(folder / "movie.mp4")
    for file in folder.glob("????????.jpg"):
        file.unlink()
