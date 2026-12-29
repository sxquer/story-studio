from sound import *
master=read(src,0)
def cut(a,b,vol=0,speed=1):
    return process(pick(master,a,b),vol,speed)
def hello(option):
    assert option in ['amber','lake','natural','reed']
    if option=='natural':
        return cut(60.40,61.02,-3.5,.919),cut(125.065,125.59,-2.2,.96)
    if option in ('lake','reed'):
        m=pick(master,125.065,125.597)
        factor=.95 if option=='lake' else .934
        gain=-2.6 if option=='lake' else -3.1
    else:
        m=pick(master,60.395,61.025)
        factor=.944
        gain=-3.5
    fx=f'asetrate={round(rate*factor)},aresample=44100:filter_size=64,volume={gain}dB,atempo=0.937'
    if option=='reed': fx=fx.replace('atempo=0.937','atempo=0.842,highshelf=f=3400:g=-1.4')
    phone=array('h',subprocess.check_output(['ffmpeg','-nostdin','-v','error','-f','s16le','-ac','1','-ar',str(rate),'-i','pipe:0','-af',fx,'-ar',str(rate),'-f','s16le','pipe:1'],input=m.tobytes()))
    return phone,process(phone,0.65,1)
def pair(opt):
    mother,answer=hello(opt)
    q=cut(57.28,60.245)+pad(.35)+mother+pad(.34)+cut(61.245,62.858,-1.2,.965)+pad(.225)+cut(62.87,66.998,-.5)
    e=cut(122.38,125.065,-1,.966)+pad(.125)+answer+pad(.72)+cut(125.817,128.443,0,.928)+pad(1.65)
    return q,e
if __name__=='__main__':
    for opt in ('amber','lake','natural'):
        q,e=pair(opt)
        write(base/(opt+'.wav'),process(q+pad(1.1)+e,-1.85))
