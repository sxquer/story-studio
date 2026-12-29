from phone import *
from splice import word
import bisect
sp=silences(src)
assert len(sp)==85
# A numbered rest is the space between two vocal phrases in the unedited take.
gaps={
0:1.91,1:.77,2:.66,3:1.46,4:.68,5:1.10,6:.98,7:.48,8:.79,
9:.54,10:.36,11:.52,12:.38,13:.72,14:.50,15:.99,16:.47,17:.76,18:.51,
19:.96,20:1.09,26:.77,28:.78,29:1.53,30:.80,32:.56,33:.68,35:.43,
37:.82,38:.62,39:1.11,41:.55,42:.73,43:.47,44:1.07,45:.58,46:.49,47:.66,48:.58,49:1.11,
50:.63,51:.94,52:.48,53:.44,54:.82,55:.47,56:.76,57:.55,58:1.14,
59:.39,60:.84,61:.45,62:.49,63:.75,64:.48,65:.69,66:.46,67:.92,68:.47,69:.50,
70:1.,71:.62,72:.55,73:.44,74:.81,75:1.24,76:.63,77:.32,78:.44,79:1.39,
80:.95,81:.35,82:.52
}
delays=[]
def with_rests(start,end):
    result=pick(orig,start,end)
    for n,dest in sorted(gaps.items(),reverse=True):
        a,b=sp[n]
        if a<=start or b>=end or b-a>=dest:continue
        offset=quietest(orig,(a+b)/2)-round(start*rate)
        extra=pad(dest-b+a)
        result[offset:offset]=extra
        delays.append(((a+b)/2,len(extra)/rate))
    return result
def line(t):return t+sum(dt for threshold,dt in delays if threshold<t)
lead=.27
frames=pad(lead)+with_rests(0,42.80)
delays.append((-1,lead))
choice=word(orig,1)
frames+=choice+with_rests(44.60,66.41)
delays.append((43.70,len(choice)/rate-1.8))
k=1
first_hello=len(frames)/rate+.26
first_reply=first_hello+len(phone(k))/rate+.42
frames+=ring(k)
delays.append((69.1,len(frames)/rate-line(69.205)))
frames+=with_rests(69.205,264.54)
last_begin=len(frames)/rate+1.48
frames+=pad(.73)+final(k)
frames=process(frames,-2.16)
write(base/'master.wav',frames)
subprocess.run(['ffmpeg','-nostdin','-y','-v','error','-i',str(base/'master.wav'),'-c:a','libmp3lame','-q:a','0','-metadata','title=Знакомый голос · Пятая редакция','-metadata','genre=Spoken Word','-metadata','language=rus',str(base/'master.mp3')],check=True)
points=[0,4.208,9.826,14.471,20.34,22.945,28.659,41.698,48.72,54.465,61.489,-1,-2,69.586,74.316,79.026,82.773,86.56,97.206,106.543,115.874,131.167,140.839,151.857,158.77,166.652,177.52,186.849,193.281,197.697,207.697,214.368,222.84,229.569,232.24,240.118,241.75,251.858,256.336,261.279,-3]
starts=[round({0:0,-1:first_hello+.118,-2:first_reply+.216,-3:last_begin+.076}.get(x,line(x)),3) for x in points]
rows=json.load(open('work/flow/episode/ready/d0a0fbe6514edb8c/director.json'))['scenes']
assert len(rows)==len(starts)
assert sorted(starts)==starts
for row,t in zip(rows,starts):print(row['id'],t,row['text'][:25])
(base/'times.json').write_text(json.dumps([round(max(0,x-.135),3) for x in starts]))
(base/'anchors.json').write_text(json.dumps(dict(zip([r['id'] for r in rows],starts))))
with (base/'rests.txt').open('w') as f:
    for n,(a,b) in enumerate(silences(base/'master.mp3')):print(n,round(a,3),round(b,3),round(b-a,3),file=f)
