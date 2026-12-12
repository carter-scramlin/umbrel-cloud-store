// The AD5X serves MJPEG. Share one connection and retain only the newest frame.
// A stopped or backgrounded phone stops renewing the idle timer.
const start = Buffer.from([255, 216]),
  end = Buffer.from([255, 217]);
export class Camera {
  constructor(host, open = fetch) {
    this.url = "http://" + host + ":8080/?action=stream";
    this.open = open;
    this.waiting = new Set();
    this.backoff = 2000;
  }
  async frame() {
    const now = Date.now();
    if (now < this.retryAt) throw new RangeError("Camera reconnecting.");
    clearTimeout(this.idle);
    this.idle = setTimeout(() => this.stream?.abort(), 2200);
    if (this.latest && now - this.updated < 800) return this.latest;
    if (!this.stream) {
      this.stream = new AbortController();
      this.pump(this.stream);
    }
    return new Promise((resolve, reject) => {
      const finish = (bytes) => {
        clearTimeout(timeout);
        this.waiting.delete(finish);
        if (bytes) resolve(bytes);
        else
          reject(
            new RangeError("Camera unavailable. Check the printer camera."),
          );
      };
      const timeout = setTimeout(() => finish(), 4600);
      this.waiting.add(finish);
    });
  }
  async pump(controller) {
    const deadline = setTimeout(() => controller.abort(), 4400);
    let buffer = Buffer.alloc(0),
      failed = false;
    try {
      const res = await this.open(this.url, {
        redirect: "error",
        signal: controller.signal,
      });
      if (!res.ok) throw Error();
      for await (const chunk of res.body) {
        buffer = Buffer.concat([buffer, chunk]);
        if (buffer.length > 2097152) throw Error();
        while (true) {
          const a = buffer.indexOf(start);
          if (a < 0) {
            buffer = buffer.subarray(-1);
            break;
          }
          const b = buffer.indexOf(end, a + 2);
          if (b < 0) {
            buffer = buffer.subarray(a);
            break;
          }
          this.latest = buffer.subarray(a, b + 2);
          this.updated = Date.now();
          this.backoff = 2000;
          deadline.refresh();
          for (const f of this.waiting) f(this.latest);
          buffer = buffer.subarray(b + 2);
        }
      }
      failed = true;
    } catch {
      failed = !controller.signal.aborted || this.waiting.size > 0;
    } finally {
      clearTimeout(deadline);
      this.stream = null;
      this.latest = null;
      for (const f of this.waiting) f();
      if (failed) {
        this.retryAt = Date.now() + this.backoff;
        this.backoff = Math.min(30000, this.backoff * 2);
      }
    }
  }
}
