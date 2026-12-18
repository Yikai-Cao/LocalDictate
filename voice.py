"""Live level display. The recognizer always receives the original recording."""
from collections import deque
import math
from pathlib import Path

import numpy as np
import onnxruntime as ort


class VoiceMeter:
    def __init__(self):
        options = ort.SessionOptions()
        options.inter_op_num_threads = options.intra_op_num_threads = 1
        model = Path(__file__).resolve().parent / 'support' / 'silero_vad' / 'data' / 'silero_vad.onnx'
        self.session = ort.InferenceSession(str(model), options, providers=['CPUExecutionProvider'])
        self.rate = np.array(16000, dtype=np.int64)
        self.reset()

    def reset(self):
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.buffer = np.zeros((1, 576), dtype=np.float32)
        self.pending = np.empty(0, dtype=np.float32)
        self.recent = deque(maxlen=48)
        self.score = self.height = 0.
        self.speaking = False

    def _probability(self, frame):
        self.buffer[0, 64:] = frame
        prob, self.state = self.session.run(None, {
            'input': self.buffer, 'state': self.state, 'sr': self.rate
        })
        self.buffer[0, :64] = frame[-64:]
        return float(prob[0, 0])

    def update(self, samples):
        # Core Audio buffers need not align with Silero's 32 ms frames.
        if self.pending.size:
            samples = np.concatenate((self.pending, samples))
        end = len(samples) // 512 * 512
        self.pending = samples[end:].copy()
        peak = 0.
        for frame in samples[:end].reshape(-1, 512):
            self.score = .38*self.score + .62*self._probability(frame)
            self.speaking = self.score > (.2 if self.speaking else .42)
            db = 10*math.log10(max(1e-12, float(np.dot(frame,frame))/512))
            self.recent.append(db)
            # Contrast with recent quieter frames shows syllables even when
            # the classifier misses speech. Steady fan noise stays low.
            floor = max(-64., sorted(self.recent)[len(self.recent)//5])
            contrast = min(1., max(0., (db-floor-3.)/21.))
            volume = min(1., max(0., (db+68.)/54.))
            ambient = .115*volume + .51*contrast*min(1., volume*2.4)
            level = min(1., max(0., (db+60.)/48.))
            speech = .20 + .80*level**.83 if self.speaking and db > -68 else 0.
            self.height = max(ambient, speech, self.height*.58)
            peak = max(peak, self.height)
        return peak if end else self.height
