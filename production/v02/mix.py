from pathlib import Path
from array import array
import subprocess,wave,sys,math,json,re
base=Path('work/v2')
src=base/'original.mp3'
def quiet():
    s=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-i',str(src),'-af','silencedetect=n=-47dB:d=0.19','-f','null','-'],capture_output=True,text=True,check=True)
    spans=[(float(a),float(b)) for a,b in re.findall(r'silence_start: ([\d.]+).*?silence_end: ([\d.]+)',s.stderr,re.S)]
    return spans
spans=quiet()
if len(sys.argv)==1:
    for i,(s,e) in enumerate(spans):
        print(f'{i:02} {s:6.2f}–{e:6.2f}   {e-s:.2f}')
    sys.exit(0)
params=json.loads((base/'mix.json').read_text())
gain=params['gain']
rate=44100
raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(src),'-vn','-ac','1','-ar',str(rate),'-af',f'volume={gain}dB','-f','s16le','-'])
frames=array('h',raw)
def pad(seconds):
    return array('h',[0])*round(rate*seconds)
events=[]
for k,length in params['gaps'].items():
    start,end=spans[int(k)]
    delta=length-(end-start)
    if delta<.015: continue
    i=round((start+end)*rate/2)
    i=min(range(i-320,i+320),key=lambda j:abs(frames[j])+abs(frames[j-1]))
    assert max(abs(x) for x in frames[i-500:i+500])<200
    events.append((i,delta))
for idx,delta in sorted(events,reverse=True):
    frames[idx:idx]=pad(delta)
frames=pad(params['in'])+frames+pad(params['out'])
dest=Path('outputs/znakomy-golos-v2')
with wave.open(str(dest.with_suffix('.wav')),"wb") as f:
    f.setparams((1,2,rate,0,"NONE","NONE"))
    f.writeframes(frames.tobytes())
print('seconds',len(frames)/rate)
subprocess.run(['ffmpeg','-n','-v','error','-i',str(dest.with_suffix('.wav')),'-c:a','libmp3lame','-q:a','1','-metadata','title=Знакомый голос','-metadata','genre=Spoken Word',str(dest.with_suffix('.mp3'))],check=True)
