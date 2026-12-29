from pathlib import Path
import math,wave,re,json,sys,subprocess
from array import array
base=Path('work/v3')
start=Path('outputs/znakomy-golos-v2.wav')
src=base/'original.mp3'
rate=44100
def read(src,gain):
    return array('h',subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(src),'-vn','-ar',str(rate),'-ac','1','-af',f'volume={gain}dB','-f','s16le','-']))
def silences(src,noise=-47,length=0.14):
    s=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-i',str(src),'-af',f'silencedetect=n={noise}dB:d={length}','-f','null','-'],capture_output=True,text=True,check=True)
    return [(float(a),float(b)) for a,b in re.findall(r'silence_start: ([\d.]+).*?silence_end: ([\d.]+)',s.stderr,re.S)]
def pad(s):
    return array('h',[0])*round(s*rate)
def report(spans):
    for i,(s,e) in enumerate(spans):
        print(f'{i:02} {s:6.3f}–{e:6.3f}   {e-s:.3f}')
def quietest(frames,t):
    i=round(t*rate)
    i=min(range(i-320,i+320),key=lambda j:abs(frames[j])+abs(frames[j-1]))
    assert max(abs(x) for x in frames[i-350:i+350])<215
    return i
def write(dest,frames):
    with wave.open(str(dest.with_suffix('.wav')),'wb') as f:
        f.setparams((1,2,rate,0,'NONE','NONE'))
        f.writeframes(frames.tobytes())
    print(dest,round(len(frames)/rate,3))
if __name__=='__main__':
    spans=silences(src)
    if len(sys.argv)==1:
        report(spans)
        sys.exit()
    mix=json.loads((base/'mix.json').read_text())
    a=read(start,0)
    b=read(src,mix['gain'])
    ai=quietest(a,mix['cut'])
    bi=quietest(b,mix['begin']) if mix.get('begin') else 0
    events=[]
    for n,target in mix['gaps'].items():
        s,e=spans[int(n)]
        idx=quietest(b,(s+e)/2)
        diff=target-(e-s)
        assert idx>bi
        if diff>0.005: events.append((idx,diff))
    for i,d in sorted(events,reverse=True):
        b[i:i]=pad(d)
    print('join at',ai/rate,'pause added',mix['join'],'new audio begins at',(ai/rate)+mix['join'])
    frames=a[:ai]+pad(mix['join'])+b[bi:]+pad(mix['tail'])
    write(Path(sys.argv[1]),frames)
