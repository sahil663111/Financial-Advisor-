/**
 * AudioWorkletProcessor forwarding mono PCM frames off the main UI thread
 * with monotonic capture sequence numbers and exact sample indices.
 * Writes explicit silence to output so downstream zero-gain sink keeps
 * the Web Audio pull graph active across Chromium/Edge without audio feedback.
 */
class ClapAudioWorkletProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._buffer = new Float32Array(512);
    this._offset = 0;
    this._frameSeq = 0;
    this._sampleCursor = 0;
  }

  process(inputs, outputs) {
    // Keep output strictly silent so sink connection never plays microphone audio
    if (outputs && outputs[0]) {
      for (let ch = 0; ch < outputs[0].length; ch++) {
        outputs[0][ch].fill(0);
      }
    }

    const input = inputs && inputs[0] && inputs[0][0];
    if (!input || input.length === 0) return true;

    for (let i = 0; i < input.length; i++) {
      if (this._offset === 0) {
        this._frameStartSample = this._sampleCursor;
      }
      this._buffer[this._offset++] = input[i];
      this._sampleCursor += 1;

      if (this._offset >= this._buffer.length) {
        const copy = new Float32Array(this._buffer);
        this.port.postMessage(
          {
            samples: copy,
            frameSeq: this._frameSeq++,
            sampleIndex: this._frameStartSample ?? Math.max(0, this._sampleCursor - copy.length),
            sampleRate: typeof sampleRate === 'number' ? sampleRate : 48000,
          },
          [copy.buffer],
        );
        this._offset = 0;
      }
    }
    return true;
  }
}

registerProcessor('clap-processor', ClapAudioWorkletProcessor);
