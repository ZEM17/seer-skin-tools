"""Lossless sheet layout and transparent sprite slicing. Does not generate artwork."""
from pathlib import Path
import argparse,json,math
from PIL import Image
from collections import defaultdict
def save(p,x):p.write_text(json.dumps(x,indent=2),encoding='utf8')
p=argparse.ArgumentParser()
p.add_argument('mode',choices=['plan','join','split'])
p.add_argument('project',type=Path)
p.add_argument('--group',type=int)
a=p.parse_args();root=a.project
d=json.loads((root/'data.json').read_text(encoding='utf8'))
folder=root/'sheets';folder.mkdir(exist_ok=True)
path=folder/'groups.json'
if a.mode=='plan':
    if path.exists():raise SystemExit('Keep existing groups.json')
    sizes=defaultdict(float);bins=defaultdict(list);groups=[]
    for frames in d['seq'].values():
        for f in frames:
            for i,alpha,x,y,u,v,l,r in f:
                if alpha:sizes[i]=max(sizes[i],math.hypot(u-x,v-y),math.hypot(l-x,r-y))
    for i,(x,y,u,v) in enumerate(d['tiles']):
        w,h=u-x,v-y;size=max(w,h,sizes[i])
        col=2 if size>=500 else 3 if size>=230 else 4 if size>=90 else 6
        bins[(1 if w>2.5*h else col,col)].append(i)
    for (c,n),ids in bins.items():
        step=4 if c==1 else n*n
        for j in range(0,len(ids),step):groups.append(dict(cols=c,ids=ids[j:j+step]))
    save(path,groups);print(len(groups),'groups');quit()
groups=json.loads(path.read_text(encoding='utf-8-sig'))
ids=[i for g in groups for i in g['ids']]
if len(set(ids))!=len(ids) or not set(ids)<=set(range(len(d['tiles']))):raise ValueError('Duplicate or invalid ID')
for n,g in enumerate(groups):
    if a.group is not None and n!=a.group:continue
    cols=g['cols'];rows=math.ceil(len(g['ids'])/cols)
    cw=1536//cols;ch=512 if cols==1 and rows>1 else cw
    if a.mode=='join':
        im=Image.new('RGBA',(cw*cols,ch*rows))
        for j,i in enumerate(g['ids']):
            b=Image.open(root/'parts'/f'{i:03}.png').convert('RGBA')
            scale=.86*min(cw/b.width,ch/b.height)
            b=b.resize((max(1,round(b.width*scale)),max(1,round(b.height*scale))),Image.Resampling.LANCZOS)
            im.alpha_composite(b,(j%cols*cw+(cw-b.width)//2,j//cols*ch+(ch-b.height)//2))
        im.save(folder/f'in{n:03}.png');continue
    file=folder/f'out{n:03}.png'
    if not file.exists():
        if a.group is not None:raise FileNotFoundError(file)
        continue
    im=Image.open(file).convert('RGBA')
    if im.getchannel('A').getextrema()[0]>12:raise ValueError('Need transparent sheet: '+str(file))
    (root/'redraw').mkdir(exist_ok=True)
    for j,i in enumerate(g['ids']):
        dest=root/'redraw'/f'{i:03}.png'
        if dest.exists():print('kept',i);continue
        x,y,r,b=d['tiles'][i];w,h=r-x,b-y
        W,H=im.width/cols,im.height/rows
        z=.86*min(W/w,H/h);cx,cy=(j%cols+.5)*W,(j//cols+.5)*H
        crop=im.crop((round(cx-W/2),round(cy-H/2),round(cx+W/2),round(cy+H/2)))
        box=crop.getchannel('A').point(lambda v:255 if v>28 else 0).getbbox()
        if not box or min(box[0],box[1],crop.width-box[2],crop.height-box[3])<1 or box[0]<(W-z*w)/2-3 or box[2]>(W+z*w)/2+3 or box[1]<(H-z*h)/2-3 or box[3]>(H+z*h)/2+3:
            print('review',n,i);continue
        ww,hh=max(1,round(z*w)),max(1,round(z*h))
        l,t=round(cx-ww/2),round(cy-hh/2)
        im.crop((l,t,l+ww,t+hh)).save(dest)
