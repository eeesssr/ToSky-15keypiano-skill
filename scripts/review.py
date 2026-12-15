"""Flag 3-second windows and plot performance against the source pitch evidence."""
import argparse, csv
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw
from score import load_score, resolve, LEVEL


def review(folder, score, shift, seconds):
    data = np.load(folder/'data.npz')
    t,p,e,attack = (data[k] for k in ['time','pitch','energy','attack'])
    length = float(data['duration'])
    notes = resolve(load_score(score,length))[0]
    top = max(np.percentile(e,95),1e-8)
    voiced = e > top*.2
    err = np.full(len(t),np.inf)
    main = np.zeros(len(t),bool)
    for a,b,q,v,r in notes:
        if LEVEL[r]!=3:
            continue
        sl = slice(*np.searchsorted(t,[a,b+.03]))
        main[sl] = True
        err[sl] = np.minimum(err[sl],abs((p[sl]+shift-q+6)%12-6))
    flags = []
    with (folder/'review.csv').open('w',encoding='utf8',newline='') as f:
        w = csv.writer(f)
        w.writerow(['start_s','end_s','main_attacks','strong_frames','missing_frames','pitch_error_gt_85_cents','check'])
        for a in range(max(1,int(np.ceil(length-3))+1)):
            b = min(a+3,length)
            sl = (t>=a)&(t<b)
            strong = sl & voiced
            count = int(strong.sum())
            miss = int((strong & ~main).sum())
            wrong = int((strong & main & (err>.85)).sum())
            starts = sum(a<=s<b and LEVEL[r]==3 for s,_,_,_,r in notes)
            flag = 'no main' if not main[sl].any() else 'inspect' if count>=10 and miss+wrong>count*.32 else ''
            if flag:
                flags.append(a)
            w.writerow([a,b,starts,count,miss,wrong,flag])
    charts = folder/'charts'
    charts.mkdir(exist_ok=True)
    peak = max(np.percentile(attack,99),1e-8)
    for i in range(0,int(np.ceil(length)),seconds):
        img = Image.new('RGB',(1500,610),'#101824')
        draw = ImageDraw.Draw(img)
        def x(s): return int(54+(s-i)*1420/seconds)
        def y(q): return int(440-(q-60)*16)
        for q in range(60,85):
            draw.line((52,y(q),1475,y(q)),'#2c3643')
            draw.text((20,y(q)-7),str(q),'#9eaebd')
        for s in range(i,i+seconds+1):
            draw.line((x(s),44,x(s),575),'#3e4755')
            draw.text((x(s)-5,580),str(s),'#e6eff8')
        draw.text((52,10),'seconds | main: gold  fill: green  back: blue  source pitch class: white (octaves repeated)  energy: cyan  attack: red','white')
        for a,b,q,v,r in notes:
            if a<i+seconds and b>i:
                draw.rectangle((x(max(i,a)),y(q)-5,x(min(i+seconds,b)),y(q)+5),['','#3f75ae','#43a881','#e79f25'][LEVEL[r]],'#101824')
        for j in np.flatnonzero((t>=i)&(t<i+seconds)):
            u = x(t[j])
            if voiced[j]:
                for q in np.arange(60+(p[j]+shift)%12,84.01,12):
                    draw.ellipse((u-1,y(q)-1,u+1,y(q)+1),'white')
            draw.line((u,508,u,508-min(49,42*e[j]/top)),'#3ac6cc')
            draw.line((u,570,u,570-min(49,42*attack[j]/peak)),'#dc7466')
        img.save(charts/f'{i:05d}.png')
    print(f'{len(flags)} windows to inspect (first 24): {flags[:24]}')

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work',type=Path)
    parser.add_argument('score',type=Path)
    parser.add_argument('--shift',type=int,required=True)
    parser.add_argument('--seconds',type=int,default=12,choices=range(2,31))
    args = parser.parse_args()
    review(args.work,args.score,args.shift,args.seconds)
