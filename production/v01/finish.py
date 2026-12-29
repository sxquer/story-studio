from pathlib import Path
import subprocess,wave
from array import array
pauses={0:0.16,11.57:0.36,31.47:0.28,42.68:0.33,67.99+0.17:0.32,79.85:0.88,90.18:0.29,98.7:0.20,100.10:0.56}
rate=44100
raw=subprocess.check_output(['ffmpeg','-v','error','-i','work/original.mp3','-ac','1','-ar',str(rate),'-af','volume=-1.8dB','-f','s16le','-'])
frames=array('h',raw)
for t,amount in reversed(pauses.items()):
    i=round(t*rate)
    if i:
        assert max(abs(x) for x in frames[i-500:i+500])<100
        i=min(range(i-90,i+90),key=lambda j:abs(frames[j])+abs(frames[j-1]))
    frames[i:i]=array('h',[0])*round(rate*amount)
frames.extend(array('h',[0])*round(rate*.54))
with wave.open("outputs/two-voices.wav","wb") as f:
    f.setparams((1,2,rate,0,"NONE","NONE"))
    f.writeframes(frames.tobytes())
