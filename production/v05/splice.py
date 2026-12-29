from sound import *
def comp(a,b):
    return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
def join(a,b,s,n=0.012):
    p=round(n*rate)
    ref=a[-p:]
    idx=max(range(0,round(rate*s),2),key=lambda q: comp(ref,b[q:q+p])) if s else 0
    b=b[idx:]
    u=array('h',[round(x+(y-x)*(.5-.5*math.cos(math.pi*j/p))) for j,(x,y) in enumerate(zip(ref,b[:p]))])
    return a[:-p]+u+b[p:]
def word(orig,k):
    a=lambda t:pick(orig,42.80,t)
    b=lambda t:pick(orig,t,44.60)
    if k==0:return a(44.6)
    if k==1:return join(a(43.691),b(43.701),.009,.017)
    if k==2:return join(a(43.688),b(43.708),.009,.027)
    old=read('work/v4/original.mp3',0)
    def body(x):return process(pick(old,x,50.594),-1.35)
    if k==3:return join(a(43.516),body(50.36),0,.005)+join(pad(.02),b(43.774),0,.004)
    if k==4:return join(join(a(43.671),body(50.466),.011,.017),b(43.742),.011,.01)
    if k==5:return join(join(a(43.517),body(50.360),0,.004),b(43.733),.011,.018)
if __name__=='__main__':
    orig=read(src,0)
    m=pad(.1)
    for k in range(6):
        y=word(orig,k)
        m+=y+pad(.37)
    write(base/'splices.wav',process(m,-1.9))
