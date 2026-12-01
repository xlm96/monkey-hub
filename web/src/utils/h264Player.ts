import JMuxer from "jmuxer";

export const FRAME_CONFIG = 0x01;
export const FRAME_KEYFRAME = 0x02;
export const FRAME_DELTA = 0x03;
export const FRAME_FALLBACK_PNG = 0x10;

export function concatBytes(a: Uint8Array, b: Uint8Array): Uint8Array {
  const out = new Uint8Array(a.byteLength + b.byteLength);
  out.set(a, 0);
  out.set(b, a.byteLength);
  return out;
}

export function parseSpsCodecString(annexB: Uint8Array): string {
  const n = annexB.byteLength;
  let i = 0;
  while (i + 3 < n) {
    let scLen = 0;
    if (annexB[i] === 0 && annexB[i + 1] === 0 && annexB[i + 2] === 1) {
      scLen = 3;
    } else if (
      i + 4 < n &&
      annexB[i] === 0 &&
      annexB[i + 1] === 0 &&
      annexB[i + 2] === 0 &&
      annexB[i + 3] === 1
    ) {
      scLen = 4;
    }
    if (scLen > 0) {
      const nalStart = i + scLen;
      if (nalStart + 3 < n && (annexB[nalStart] & 0x1f) === 7) {
        const p = annexB[nalStart + 1].toString(16).padStart(2, "0");
        const c = annexB[nalStart + 2].toString(16).padStart(2, "0");
        const l = annexB[nalStart + 3].toString(16).padStart(2, "0");
        return `avc1.${p}${c}${l}`;
      }
      i = nalStart;
    } else {
      i += 1;
    }
  }
  return "avc1.42e01f";
}

export class WebCodecsH264Player {
  private canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D | null;
  private decoder: VideoDecoder | null = null;
  private spsPps: Uint8Array | null = null;
  private waitingForKeyframe = true;
  private configuredCodec = "";
  private onResize?: (width: number, height: number) => void;
  private onFrame?: () => void;
  private onError?: (err: string) => void;

  static isSupported(): boolean {
    return typeof window !== "undefined" && typeof window.VideoDecoder === "function";
  }

  constructor(options: {
    canvas: HTMLCanvasElement;
    onResize?: (width: number, height: number) => void;
    onFrame?: () => void;
    onError?: (err: string) => void;
  }) {
    this.canvas = options.canvas;
    this.ctx = options.canvas.getContext("2d");
    this.onResize = options.onResize;
    this.onFrame = options.onFrame;
    this.onError = options.onError;
  }

  private ensureDecoder(): VideoDecoder {
    if (this.decoder && this.decoder.state !== "closed") {
      return this.decoder;
    }
    this.decoder = new VideoDecoder({
      output: (frame: VideoFrame) => {
        try {
          const w = frame.displayWidth || frame.codedWidth;
          const h = frame.displayHeight || frame.codedHeight;
          if (w > 0 && h > 0 && (this.canvas.width !== w || this.canvas.height !== h)) {
            this.canvas.width = w;
            this.canvas.height = h;
            this.onResize?.(w, h);
          }
          if (this.ctx) {
            this.ctx.drawImage(frame, 0, 0);
          }
          this.onFrame?.();
        } finally {
          frame.close();
        }
      },
      error: (err: DOMException) => {
        this.waitingForKeyframe = true;
        this.onError?.(err?.message || "WebCodecs VideoDecoder error");
      },
    });
    return this.decoder;
  }

  feedConfig(data: Uint8Array): void {
    this.spsPps = new Uint8Array(data);
    this.waitingForKeyframe = true;
    const codec = parseSpsCodecString(this.spsPps);
    const dec = this.ensureDecoder();
    if (this.configuredCodec === codec && dec.state === "configured") {
      return;
    }
    try {
      dec.configure({
        codec,
        optimizeForLatency: true,
        hardwareAcceleration: "prefer-hardware",
      });
      this.configuredCodec = codec;
    } catch {
      dec.configure({
        codec,
        optimizeForLatency: true,
        hardwareAcceleration: "no-preference",
      });
      this.configuredCodec = codec;
    }
  }

  feedFrame(isKey: boolean, ptsUs: number, data: Uint8Array): void {
    if (!this.decoder || this.decoder.state !== "configured") {
      return;
    }
    if (!isKey && this.waitingForKeyframe) {
      return;
    }
    if (!isKey && this.decoder.decodeQueueSize > 10) {
      this.waitingForKeyframe = true;
      return;
    }

    let payload = data;
    if (isKey) {
      if (this.spsPps && this.spsPps.byteLength > 0) {
        payload = concatBytes(this.spsPps, data);
      }
      this.waitingForKeyframe = false;
    }

    try {
      const chunk = new EncodedVideoChunk({
        type: isKey ? "key" : "delta",
        timestamp: ptsUs,
        data: payload,
      });
      this.decoder.decode(chunk);
    } catch (err: any) {
      this.waitingForKeyframe = true;
      this.onError?.(err?.message || "EncodedVideoChunk decode failed");
    }
  }

  destroy(): void {
    if (this.decoder) {
      try {
        if (this.decoder.state !== "closed") {
          this.decoder.close();
        }
      } catch {
        // ignore close errors
      }
      this.decoder = null;
    }
    this.configuredCodec = "";
    this.spsPps = null;
    this.waitingForKeyframe = true;
  }
}

export class MseH264Player {
  private video: HTMLVideoElement;
  private jmuxer: JMuxer | null = null;
  private spsPps: Uint8Array | null = null;
  private waitingForKeyframe = true;
  private onFrame?: () => void;

  static isSupported(): boolean {
    return (
      typeof window !== "undefined" &&
      typeof (window.MediaSource || (window as any).WebKitMediaSource) !== "undefined"
    );
  }

  constructor(options: {
    video: HTMLVideoElement;
    fps: number;
    onFrame?: () => void;
    onError?: (err: string) => void;
  }) {
    this.video = options.video;
    this.onFrame = options.onFrame;
    this.jmuxer = new JMuxer({
      node: options.video,
      mode: "video",
      videoCodec: "H264",
      flushingTime: 100,
      maxDelay: 350,
      clearBuffer: true,
      fps: options.fps || 15,
      debug: false,
      onUnsupportedCodec: (codec) => {
        options.onError?.(`浏览器 MSE 不支持解码格式: ${codec}`);
      },
      onError: (err) => {
        options.onError?.(String(err || "MSE playback error"));
      },
    });
  }

  feedConfig(data: Uint8Array): void {
    this.spsPps = new Uint8Array(data);
    this.waitingForKeyframe = true;
  }

  feedFrame(isKey: boolean, data: Uint8Array): void {
    if (!this.jmuxer) return;
    if (!isKey && this.waitingForKeyframe) return;

    let payload = data;
    if (isKey) {
      if (this.spsPps && this.spsPps.byteLength > 0) {
        payload = concatBytes(this.spsPps, data);
      }
      this.waitingForKeyframe = false;
    }

    this.jmuxer.feed({ video: payload });
    this.onFrame?.();

    if (this.video.paused) {
      this.video.play().catch(() => {});
    }
    try {
      if (this.video.buffered.length > 0) {
        const end = this.video.buffered.end(this.video.buffered.length - 1);
        if (end - this.video.currentTime > 0.65) {
          this.video.currentTime = Math.max(0, end - 0.12);
        }
      }
    } catch {
      // ignore seeking race
    }
  }

  destroy(): void {
    if (this.jmuxer) {
      try {
        this.jmuxer.destroy();
      } catch {
        // ignore destroy errors
      }
      this.jmuxer = null;
    }
    this.spsPps = null;
    this.waitingForKeyframe = true;
  }
}
