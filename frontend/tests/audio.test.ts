import { expect, it } from 'vitest';
import { encodeMonoPcm16Wav } from '../src/audio';

it('encodes mono PCM audio at its original sample rate as a WAV upload', async () => {
  const wav = encodeMonoPcm16Wav(new Float32Array([0,0.5,-0.5]),16000);
  const bytes = await new Promise<Uint8Array>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(reader.error);
    reader.onload = () => resolve(new Uint8Array(reader.result as ArrayBuffer));
    reader.readAsArrayBuffer(wav);
  });
  expect(wav.type).toBe('audio/wav');
  expect(new TextDecoder().decode(bytes.slice(0,4))).toBe('RIFF');
  expect(new TextDecoder().decode(bytes.slice(8,12))).toBe('WAVE');
  expect(bytes.length).toBe(50);
});
