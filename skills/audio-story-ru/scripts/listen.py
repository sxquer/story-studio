#!/usr/bin/env python3
"""Собрать автономную страницу с записью и отметками слушателя."""
from pathlib import Path
import argparse, base64, json, math, subprocess, array, sys, html, re

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ready",type=Path,help="Папка принятой версии с director.json")
    parser.add_argument("mp3",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--times",type=Path,help="JSON с секундами начала каждой сцены")
    args=parser.parse_args()
    meta=json.loads((args.ready/'director.json').read_text(encoding='utf8'))
    pack=args.ready.parent.parent/"reviews"/meta["revision"]
    draft=json.loads((pack/'draft.json').read_text(encoding='utf8'))
    if draft["scenes"]!=meta["scenes"]:
        sys.exit("Версии текста не совпали")
    proc=subprocess.run(["ffmpeg","-v","error","-xerror","-protocol_whitelist","file","-f","mp3","-i",str(args.mp3.resolve()),"-ac","1","-ar","8000","-f","s16le","-"],stdout=subprocess.PIPE,check=True)
    samples=array.array('h',proc.stdout)
    if sys.byteorder=="big": samples.byteswap()
    dur=len(samples)/8000
    if dur<0.1 or not any(samples): sys.exit("Нет сигнала в записи")
    times=None
    if args.times:
        times=json.loads(args.times.read_text(encoding='utf8'))
        if len(times)!=len(draft['scenes']) or not all(isinstance(t,(float,int)) and 0<=t<dur for t in times) or sorted(set(times))!=times or times[0]!=0:
            sys.exit("Укажите последовательные начала сцен в секундах от нуля до конца записи")
    span=len(samples)/192
    power=[math.sqrt(sum(x*x for x in samples[int(i*span):int((i+1)*span)])/span) for i in range(192)]
    data=dict(title=draft["title"],rev=meta["revision"],text=[s["text"] for s in draft["scenes"]],ids=[s["id"] for s in draft["scenes"]],times=times,duration=dur,peaks=[round(math.sqrt(x/max(power)),3) for x in power])
    template=(Path(__file__).resolve().parents[1]/'assets'/'listen.html').read_text(encoding='utf8')
    values={'TITLE':html.escape(data['title']),'DATA':json.dumps(data,ensure_ascii=False).replace('<','\\u003c'),'AUDIO':base64.b64encode(args.mp3.read_bytes()).decode('ascii')}
    page=re.sub(r'@@(TITLE|DATA|AUDIO)@@',lambda m:values[m[1]],template)
    with args.output.open("x",encoding="utf8") as f: f.write(page)
    print(f"Готово · {dur:.1f} с · {args.output}")

if __name__=="__main__": main()
