/**
 * AudioWorkletProcessor forwarding PCM audio frames off the main UI thread
 * for low-latency double-clap transient detection and RMS level metering.
 */
class ClapAudioWorkletProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._buffer = new Float32Array(512);
    this._offset = 0;
  }

  process(inputs) {
    const input = inputs && inputs[0] && inputs[0][0];
    if (!input) return true;

    for (let i = 0; i < input.length; i++) {
      this._buffer[this._offset++] = input[i];
      if (this._offset >= this._buffer.length) {
        const copy = new Float32Array(this._buffer);
        this.port.postMessage({ samples: copy }, [copy.buffer]);
        this._offset = 0;
      }
    }
    return true;
  }
}

registerProcessor('clap-processor', ClapAudioWorkletProcessor);
