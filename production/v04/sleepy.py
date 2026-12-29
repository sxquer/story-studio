from mix import *
import mix
def drowsy(option):
    m=pick(master,125.065,125.603)
    fx='asetrate=41700,aresample=44100:filter_size=64,atempo=0.78,atempo=0.88,highshelf=f=2800:g=-2.4,volume=-3.4dB'
    phone=array('h',subprocess.check_output(['ffmpeg','-nostdin','-v','error','-f','s16le','-ac','1','-ar',str(rate),'-i','pipe:0','-af',fx,'-ar',str(rate),'-f','s16le','pipe:1'],input=m.tobytes()))
    for i in range(len(phone)):
        sec=i/rate
        env=min(1,max(0,(sec-.044)/.19),max(0,(len(phone)/rate-sec-.075)/.17))
        phone[i]=round(phone[i]*(.26+.74*env))
    return pad(.35)+phone, process(phone,.65,1)
mix.hello=drowsy
if __name__=='__main__':
    q,e=pair('reed')
    write(base/'drowsy.wav',process(q+pad(.85)+e,-1.82))
