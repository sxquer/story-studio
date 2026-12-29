from sleepy import *
spans=silences(src)
targets={0:1.80,1:.69,2:.66,3:1.44,4:.72,5:1.05,6:.82,7:.76,8:.43,9:.59,10:.55,11:1.04,12:.57,13:1.43,14:.66,16:.66,24:.49,25:.81,26:.48,27:.94,28:.54,29:.80,30:1.02,31:.47,32:.52,33:.70,34:.49,35:.49,36:.58,37:1.31,38:.63,39:1.08,40:.29}
def grow(start,end):
    result=cut(start,end)
    for n,dest in sorted(targets.items(),reverse=True):
        a,b=spans[n]
        if a<=start or b>=end or b-a>=dest:continue
        off=quietest(master,(a+b)/2)-round(start*rate)
        result[off:off]=pad(dest-b+a)
    return result
q,e=pair('reed')
a=pad(.22)+grow(0,57.27)
b=grow(67.35,122.4)
frames=process(a+pad(.49)+q+pad(.57)+b+pad(1.04)+e,-1.82)
write(base/'revised.wav',frames)
subprocess.run(['ffmpeg','-nostdin','-n','-v','error','-i',str(base/'revised.wav'),'-c:a','libmp3lame','-q:a','0','-metadata','title=Знакомый голос · Четвёртая редакция','-metadata','genre=Spoken Word',str(base/'revised.mp3')],check=True)
report(silences(base/'revised.mp3'))
