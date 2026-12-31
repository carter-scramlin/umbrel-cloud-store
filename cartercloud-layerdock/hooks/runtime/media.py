import io, os, shutil, subprocess, time, math, hashlib, threading
from collections import deque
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


class Evidence:
    """Require recent, distinct frames and a fresh positive to confirm a warning."""

    def __init__(self):
        self.window = deque(maxlen=4)
        self.clear()

    def clear(self):
        self.window.clear()
        self.label = "Waiting for camera"

    def observe(self, raw, score, stamp):
        code = hashlib.sha256(raw).digest()
        if (
            score is None
            or not math.isfinite(score)
            or any(row[0] == code for row in self.window)
        ):
            self.clear()
            self.label = "Check camera"
            return False
        if self.window and stamp - self.window[-1][1] > max(
            12, 2 * float(os.getenv("SAMPLE_SECONDS", "4"))
        ):
            self.clear()
        high = score >= 0.70
        self.window.append((code, stamp, high))
        hits = sum(x[2] for x in self.window)
        self.label = f"Possible failure · {hits}/3" if high else "Monitoring"
        return high and hits >= 3


class Camera:
    def __init__(self):
        self.url = ""
        self.latest = (0, None)
        self.score = None
        self.session = None
        self.lock = threading.Lock()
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
        with self.lock:
            return self._predict(raw)

    def _predict(self, raw):
        import onnxruntime as ort, numpy as np

        if self.session is None:
            opt = ort.SessionOptions()
            opt.intra_op_num_threads = int(os.getenv("ORT_THREADS", "1"))
            opt.inter_op_num_threads = 1
            model = Path(__file__).with_name("failure.onnx")
            need(
                hashlib.sha256(model.read_bytes()).hexdigest()
                == "6416a94903810842313614260ba6d6800edb284e4c080970cc395b917891debb",
                "Vision model integrity error",
            )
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
        need(logits.shape == (2,) and np.isfinite(logits).all(), "Invalid model output")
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
