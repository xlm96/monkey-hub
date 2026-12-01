declare module "jmuxer" {
  export interface JMuxerOptions {
    node: string | HTMLVideoElement;
    mode?: "both" | "video" | "audio";
    videoCodec?: "H264" | "H265";
    flushingTime?: number;
    maxDelay?: number;
    clearBuffer?: boolean;
    fps?: number;
    readFpsFromTrack?: boolean;
    debug?: boolean;
    onReady?: () => void;
    onError?: (err: unknown) => void;
    onUnsupportedCodec?: (codec: string) => void;
  }

  export default class JMuxer {
    constructor(options: JMuxerOptions);
    feed(data: {
      video?: Uint8Array;
      audio?: Uint8Array;
      duration?: number;
      compositionTimeOffset?: number;
      isLastVideoFrameComplete?: boolean;
    }): void;
    reset(): void;
    destroy(): void;
  }
}
