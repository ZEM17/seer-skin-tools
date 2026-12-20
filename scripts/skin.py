import argparse,base64,hashlib,json,math
from pathlib import Path
import UnityPy,etcpak,numpy as np
from PIL import Image
from UnityPy.streams.EndianBinaryReader import EndianBinaryReader_Memoryview as Reader


def check(ok,msg):
    if not ok: raise ValueError(msg)
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,data):p.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(blob):
    e=UnityPy.load(blob)
    ts=[o for o in e.objects if o.type.name=='Texture2D']
    cs=[(o,o.read_typetree()) for o in e.objects if o.type.name=='MonoBehaviour']
    cs=[pair for pair in cs if 'Sequences' in pair[1]]
    check(len(ts)==len(cs)==1,'Expected one atlas and one SwfClipAsset')
    obj,clip=cs[0]
    tex=ts[0].read()
    w,h=tex.m_Width,tex.m_Height
    uv={};seq={};tiles=[]
    for action in clip['Sequences']:
        name=action['Name']
        check(name not in seq and action['Frames'],'Missing frames or duplicate action')
        frames=seq[name]=[]
        for frame in action['Frames']:
            m=frame['MeshData'];layers=[];frames.append(layers)
            n=len(m['Vertices'])
            check(n%4==0 and len(m['UVs'])==len(m['MulColors'])==n//2 and not any(m['AddColors']) and len(m['SubMeshes'])<=1,'Unsupported mesh or additive color')
            for j in range(0,n,4):
                u,v=m['UVs'][j//2:j//2+2]
                col,a=m['MulColors'][j//2:j//2+2]
                check(col==0x2000200 and a>>16==512 and a%65536<=512,'Unsupported tint')
                if (u,v) not in uv:
                    x,y,r,b=round((u>>16)*w/65536),h-round((v%65536)*h/65536),round((v>>16)*w/65536),h-round((u%65536)*h/65536)
                    check(0<=x<r<=w and 0<=y<b<=h,'Invalid UV')
                    tiles.append([x,y,r,b]);uv[u,v]=len(uv)
                ps=m['Vertices'][j:j+4]
                check(all(abs(ps[0][k]+ps[2][k]-ps[1][k]-ps[3][k])<.001 for k in 'xy'),'Non-affine quad')
                layers.append([uv[u,v],a%65536/512,*[round(t,4) for i in (0,1,3) for t in (100*ps[i]['x'],-100*ps[i]['y'])]])
    check(seq and clip['FrameRate']>0,'Invalid timeline')
    return e,obj,clip,tex,dict(sha=sha(blob),size=[w,h],fps=clip['FrameRate'],tiles=tiles,seq=seq),list(uv)

def extract(src,p):
    e,o,c,t,d,uv=parse(src.read_bytes())
    p.mkdir(parents=True,exist_ok=False)
    (p/'parts').mkdir()
    im=t.image.convert('RGBA');im.save(p/'atlas.png')
    for i,r in enumerate(d['tiles']):
        im.crop(r).transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(p/'parts'/f'{i:03}.png')
    dump(p/'data.json',d);dump(p/'clip.json',c)
    print(t.m_Name,t.m_TextureFormat,d['size'],d['fps'],len(uv),{k:len(v) for k,v in d['seq'].items()})

def audit(d):
    for k,frames in d['seq'].items():
        motion=[];swaps=[]
        for i,m in enumerate(frames):
            n=frames[(i+1)%len(frames)]
            motion.append(max((max(abs(a-b) for a,b in zip(t[2:],u[2:])) for t,u in zip(m,n) if t[0]==u[0]),default=0))
            swaps.append(abs(len(m)-len(n))+sum(a[0]!=b[0] for a,b in zip(m,n)))
        print(k,'frames',len(frames),'loop delta',round(motion[-1],3),'max swaps',max(swaps),'largest matching-slot deltas',[(i+1,(i+1)%len(frames)+1,round(motion[i],2)) for i in sorted(range(len(frames)),key=motion.__getitem__,reverse=True)[:4]])

def preview(p,d,out):
    template=(Path(__file__).resolve().parents[1]/'assets/player.html').read_text(encoding='utf8')
    imgs=[base64.b64encode(part(p,i).read_bytes()).decode() for i in range(len(d['tiles']))]
    text=template.replace('FILES_JSON',json.dumps(imgs)).replace('DATA_JSON',json.dumps(d,allow_nan=False).replace('<',r'\u003c'))
    check(not out.exists(),'Choose a new preview filename')
    out.write_text(text,encoding='utf8')
def part(p,i):
    f=p/'redraw'/f'{i:03}.png'
    return f if f.exists() else p/'parts'/f.name

def pack(src,p,d,out):
    check(not out.exists(),'Choose a new output filename')
    e,o,c,t,base,uv=parse(src.read_bytes())
    check(all(base[k]==d[k] for k in ['sha','size','fps','tiles']) and set(base['seq'])==set(d['seq']),'Source mismatch')
    st=t.m_StreamData
    w,h=d['size']
    check(t.m_TextureFormat==25 and t.m_MipCount==1 and w%4==h%4==0 and st.size==w*h,'Need streamed BC7, 1 mip')
    original=t.image.convert('RGBA')
    used=set()
    for s in c['Sequences']:
        k=s['Name']
        for fr,old,new in zip(s['Frames'],base['seq'][k],d['seq'][k],strict=True):
            m=fr['MeshData']
            for j,(a,b) in enumerate(zip(old,new,strict=True)):
                i,alpha,x,y,u,v,l,r=b
                check(type(i)==int and 0<=i<len(uv) and 0<=alpha<=1 and all(map(math.isfinite,b)),'Invalid layer')
                used.add(i)
                if a==b:continue
                m['UVs'][2*j:2*j+2]=uv[i]
                m['MulColors'][2*j+1]=0x2000000+round(512*alpha)
                if a[2:]!=b[2:]:
                    m['Vertices'][4*j:4*j+4]=[dict(x=X/100,y=-Y/100) for X,Y in [(x,y),(u,v),(u+l-x,v+r-y),(l,r)]]
    o.save_typetree(c)
    check(len(o.data)==o.byte_size,'Changed clip size')
    changed=[]
    for i,(x,y,r,b) in enumerate(base['tiles']):
        f=part(p,i)
        if f.parent.name!='redraw':continue
        with Image.open(f) as pic:
            check('A' in pic.getbands(),'Need RGBA input')
            im=pic.convert('RGBA').resize((r-x,b-y),Image.Resampling.LANCZOS)
        original.paste(im.transpose(Image.Transpose.FLIP_TOP_BOTTOM),(x,y));changed.append(i)
    name=st.path.split('/')[-1];reader=e.file.files[name]
    bc=etcpak.compress_bc7(original.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes(),w,h) if changed else reader.bytes[st.offset:st.offset+st.size]
    check(len(bc)==st.size and 0<=st.offset<=len(reader.bytes)-st.size,'Stream range')
    replacement=Reader(reader.bytes[:st.offset]+bc+reader.bytes[st.offset+st.size:])
    replacement.flags=reader.flags;e.file.files[name]=replacement
    result=e.file.save(packer='original')
    verify=UnityPy.load(result)
    objects={q.path_id:q.get_raw_data() for q in verify.objects}
    check(objects=={q.path_id:o.data if q.path_id==o.path_id else q.get_raw_data() for q in e.objects},'Object verification failed')
    check(verify.file.files[name].bytes==replacement.bytes,'Resource mismatch')
    picture=next(q.read().image for q in verify.objects if q.type.name=='Texture2D')
    def sample(pic):return np.asarray(pic.convert('RGBA'))[::4,::4].astype(float)
    a,b=sample(original),sample(picture)
    diff=np.abs(a-b)[a[:,:,3]>100].mean(axis=0)
    check(np.all(diff<16),'BC7 error '+str(diff))
    report=dict(sha256=sha(result),mean_error=diff.tolist(),edited=changed,original=sorted(used-set(changed)))
    out.write_bytes(result);dump(out.with_name(out.name+'.json'),report)
    print('Verified',len(result),'bytes;',len(changed),'repainted')

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('mode',choices=['extract','preview','audit','pack'])
    a.add_argument('project',type=Path)
    a.add_argument('--source',type=Path);a.add_argument('--out',type=Path)
    args=a.parse_args();p=args.project
    if args.mode=='extract':extract(args.source,p)
    else:
        d=read(p/'data.json')
        if args.mode=='audit':audit(d)
        if args.mode=='preview':preview(p,d,args.out)
        if args.mode=='pack':pack(args.source,p,d,args.out)

