from audio import *
r=read(base/'rough.wav',0)
def between(a,b):return r[round(a*rate):round(b*rate)]
def color(a,b,fx):
    seg=between(a,b)
    return array('h',subprocess.check_output(['ffmpeg','-nostdin','-v','error','-f','s16le','-ac','1','-ar',str(rate),'-i','pipe:0','-af',fx,'-ar',str(rate),'-f','s16le','pipe:1'],input=seg.tobytes()))
def modify(speed1,speed2,vol1):
    first=between(0,112.80)
    phone=color(112.80,115.92,f'volume={vol1}dB,atempo={speed1}')
    last=color(116.55,119.36,f'volume=-0.15dB,atempo={speed2}')
    return first+phone+pad(0.63)+last+pad(1.51)
write(base/'slow',modify(.95,.90,-2.45))
write(base/'soft',modify(.966,.948,-2))
