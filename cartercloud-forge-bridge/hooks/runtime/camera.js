// One upstream stream per printer. An outstanding frame request counts as a viewer,
// even on a slow first frame. Idle time starts only after the last viewer is served.
const start = Buffer.from([255, 216]),
  end = Buffer.from([255, 217]);
export class Camera {
  constructor(host, open = fetch) {
    this.url = "http://" + host + ":8080/?action=";
    this.open = open;
    this.waiting = new Set();
    this.backoff = 2000;
    this.retryAt = 0;
  }
  idleAfterResponse() {
    clearTimeout(this.idle);
    if (!this.waiting.size)
      this.idle = setTimeout(
        () => this.stream?.abort(),
        this.recording ? 20000 : 4200,
      );
  }
  async frame() {
    const now = Date.now();
    if (now < this.retryAt)
      throw new RangeError(
        "Printer camera offline. Retrying in " +
          Math.ceil((this.retryAt - now) / 1000) +
          "s.",
      );
    clearTimeout(this.idle);
    if (this.latest && now - this.updated < 700) {
      this.idleAfterResponse();
      return this.latest;
    }
    return new Promise((resolve, reject) => {
      const finish = (bytes) => {
        clearTimeout(timeout);
        this.waiting.delete(finish);
        this.idleAfterResponse();
        if (bytes) resolve(bytes);
        else
          reject(
            new RangeError(
              "No frames from AD5X. Check the camera at the printer.",
            ),
          );
      };
      const timeout = setTimeout(() => finish(), 9600);
      this.waiting.add(finish);
      if (!this.stream) this.pump();
    });
  }
  async pump() {
    for (const mode of ["stream", "snapshot"]) {
      const controller = (this.stream = new AbortController());
      const deadline = setTimeout(
        () => controller.abort(),
        mode === "stream" ? 6000 : 3000,
      );
      let buffer = Buffer.alloc(0);
      try {
        const res = await this.open(this.url + mode, {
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
            if (b < 0) break;
            this.latest = buffer.subarray(a, b + 2);
            this.updated = Date.now();
            this.backoff = 2000;
            deadline.refresh();
            for (const f of this.waiting) f(this.latest);
            buffer = buffer.subarray(b + 2);
          }
        }
      } catch {
        /* Retry a stalled stream as a single snapshot. */
      } finally {
        clearTimeout(deadline);
        controller.abort();
      }
      if (!this.waiting.size) break;
    }
    this.stream = null;
    if (this.waiting.size) {
      this.latest = null;
      this.retryAt = Date.now() + this.backoff;
      this.backoff = Math.min(30000, this.backoff * 2);
      for (const f of this.waiting) f();
    }
  }
}
