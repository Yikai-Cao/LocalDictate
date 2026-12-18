"""Speech-sensitive meter. The recognizer always receives the full recording."""
from pathlib import Path
import math
import numpy as np
import onnxruntime as ort


class VoiceMeter:
    def __init__(self):
        options = ort.SessionOptions()
        options.inter_op_num_threads = options.intra_op_num_threads = 1
        model = Path(__file__).resolve().parent / 'support' / 'silero_vad' / 'data' / 'silero_vad.onnx'
        self.session = ort.InferenceSession(str(model),options,providers=['CPUExecutionProvider'])
        self.rate = np.array(16000,dtype=np.int64)
        self.reset()

    def reset(self):
        self.state = np.zeros((2,1,128),dtype=np.float32)
        self.buffer = np.zeros((1,576),dtype=np.float32)
        self.score = self.height = 0.
        self.speaking = False

    def update(self, samples):
        # 32 ms at 16 kHz, preceded by 64 samples of context.
        self.buffer[0,64:] = samples
        prob,self.state = self.session.run(None,{'input':self.buffer,'state':self.state,'sr':self.rate})
        self.buffer[0,:64] = samples[-64:]
        self.score = .55*self.score + .45*float(prob[0,0])
        self.speaking = self.score > (.32 if self.speaking else .58)
        db = 10*math.log10(max(1e-12,float(np.dot(samples,samples))/512))
        # A dim short bar confirms audio input even when there is no speech.
        background = .065*min(1.,max(0.,(db+66)/46))
        speech = .16+.84*min(1.,max(0.,(db+49)/42))**1.25
        raw = speech*self.score if self.speaking else background
        self.height = max(raw, self.height*.62)
        return self.height
