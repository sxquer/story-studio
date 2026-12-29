from sound import *
orig=read(src,0)
def tune(y,fx):
    return array('h',subprocess.check_output(['ffmpeg','-nostdin','-v','error','-f','s16le','-ar',str(rate),'-ac','1','-i','pipe:0','-af',fx,'-ar',str(rate),'-f','s16le','pipe:1'],input=y.tobytes()))
def extract(a,b,db=0,speed=1):
    return process(pick(orig,a,b),db,speed)
def phone(k):
    if k==1:
        src=extract(66.57,67.218)
        pitch=.928;tempo=.734
    if k==2:
        src=extract(267.187,267.825)
        pitch=.939;tempo=.754
    if k==3:
        return pick(read('work/v4/revised.wav',0),66.637,67.537)
    y=tune(src,f'asetrate={round(rate*pitch)},aresample=44100:filter_size=64,atempo={tempo},highshelf=f=2900:g=-2.8,volume=-3.2dB')
    o=.123 if k==1 else .028
    for i in range(len(y)):
        env=min(1,max(0,(i/rate-o)/.166),max(0,((len(y)-i)/rate-.117)/.195))
        y[i]=round(y[i]*(.24+.76*env))
    return y
def ring(k):
    m=phone(k)
    return pad(.26)+m+pad(.42)+extract(67.49,69,-.8,.975)+pad(.24)
def final(k):
    m=phone(k)
    a=tune(extract(264.558,267.185),'asetrate=43180,aresample=44100:filter_size=64,atempo=0.944,volume=-1.9dB')
    b=tune(extract(267.967,271),'atempo=0.918,highshelf=f=3100:g=-0.8,volume=-1.1dB')
    return pad(.75)+a+pad(.15)+process(m,.55)+pad(.87)+b+pad(1.66)
if __name__=='__main__':
 for k in (1,2,3):
    result=extract(64.20,66.41)+ring(k)+extract(69.205,71.54)+pad(.85)+extract(261.05,264.54)+pad(.69)+final(k)
    write(base/('phone'+str(k)+'.wav'),process(result,-2.15))
