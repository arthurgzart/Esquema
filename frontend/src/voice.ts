// Voice Input (Web Speech API) & Audio Output (Web Audio API)

export class VoiceInput {
  private recognition: SpeechRecognition | null = null;
  private shouldListen = false;
  private paused = false;
  private onTranscriptCb: ((text: string) => void) | null = null;
  private onErrorCb: ((error: string) => void) | null = null;

  constructor() {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) return;

    this.recognition = new SR();
    this.recognition.continuous = true;
    this.recognition.interimResults = true;
    this.recognition.lang = "pt-BR";

    this.recognition.onresult = (e: SpeechRecognitionEvent) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal && this.onTranscriptCb) {
          this.onTranscriptCb(e.results[i][0].transcript.trim());
        }
      }
    };

    this.recognition.onend = () => {
      if (this.shouldListen && !this.paused) {
        try { this.recognition?.start(); } catch {}
      }
    };

    this.recognition.onerror = (e: SpeechRecognitionErrorEvent) => {
      if (e.error === "not-allowed") {
        this.onErrorCb?.("Microphone access denied");
      }
      // "no-speech" and "aborted" are expected, ignore
    };
  }

  onTranscript(cb: (text: string) => void) { this.onTranscriptCb = cb; }
  onError(cb: (error: string) => void) { this.onErrorCb = cb; }

  start() {
    this.shouldListen = true;
    this.paused = false;
    try { this.recognition?.start(); } catch {}
  }

  stop() {
    this.shouldListen = false;
    this.paused = false;
    this.recognition?.abort(); // CRITICAL: abort() not stop()
  }

  pause() {
    this.paused = true;
    this.recognition?.abort(); // abort discards buffered audio
  }

  resume() {
    this.paused = false;
    if (this.shouldListen) {
      try { this.recognition?.start(); } catch {}
    }
  }

  isAvailable(): boolean { return this.recognition !== null; }
}


export class AudioPlayer {
  private audioCtx: AudioContext;
  private analyser: AnalyserNode;
  private queue: AudioBuffer[] = [];
  private currentSource: AudioBufferSourceNode | null = null;
  private playing = false;
  private onFinishedCb: (() => void) | null = null;
  private unlocked = false;

  constructor() {
    this.audioCtx = new AudioContext();
    this.analyser = this.audioCtx.createAnalyser();
    this.analyser.fftSize = 256;
    this.analyser.smoothingTimeConstant = 0.8;
    this.analyser.connect(this.audioCtx.destination);
  }

  getAnalyser(): AnalyserNode { return this.analyser; }

  async ensureUnlocked(): Promise<boolean> {
    if (this.audioCtx.state === "suspended") {
      // Show unlock overlay
      const overlay = document.createElement("div");
      overlay.id = "audio-unlock";
      overlay.innerHTML = `<h2>CLIQUE PARA ATIVAR O ÁUDIO</h2><p>O Chrome precisa de um clique antes que eu possa falar, senhor.</p>`;
      document.body.appendChild(overlay);

      return new Promise(resolve => {
        const unlock = async () => {
          await this.audioCtx.resume();
          overlay.remove();
          this.unlocked = true;
          resolve(true);
        };
        overlay.addEventListener("click", unlock);
        document.addEventListener("keydown", unlock, { once: true });
      });
    }
    this.unlocked = true;
    return true;
  }

  async enqueue(base64: string) {
    if (!this.unlocked) await this.ensureUnlocked();
    try {
      const binary = atob(base64);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      const buffer = await this.audioCtx.decodeAudioData(bytes.buffer);
      this.queue.push(buffer);
      if (!this.playing) this.playNext();
    } catch (e) {
      console.error("Audio decode failed:", e);
    }
  }

  private playNext() {
    if (this.queue.length === 0) {
      this.playing = false;
      this.onFinishedCb?.();
      return;
    }
    this.playing = true;
    const buffer = this.queue.shift()!;
    const source = this.audioCtx.createBufferSource();
    source.buffer = buffer;
    source.connect(this.analyser);
    source.onended = () => this.playNext();
    source.start();
    this.currentSource = source;
  }

  stop() {
    this.queue = [];
    if (this.currentSource) {
      try { this.currentSource.stop(); } catch {}
      this.currentSource = null;
    }
    this.playing = false;
  }

  onFinished(cb: () => void) { this.onFinishedCb = cb; }
}
