"""Compare reimported orthographic renders to independently masked sheet views."""
from pathlib import Path
import json
import hashlib
import cv2
import numpy as np
import sys


def drawing(sheet,center,top,bottom):
    scale=540/(bottom-top)
    transform=np.float32([[scale,0,312-center*scale],[0,scale,42-top*scale]])
    rgb=cv2.warpAffine(sheet,transform,(624,624),borderValue=(255,255,255))
    # Remove narrow construction lines and detached callout lettering.
    dark=(cv2.cvtColor(rgb,cv2.COLOR_BGR2GRAY)<208).astype('uint8')
    dark[:38]=dark[587:]=0
    opened=cv2.morphologyEx(dark,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(7,7)))
    count,labels,stats,_=cv2.connectedComponentsWithStats(opened)
    label=1+np.argmax(stats[1:,4])
    mask=labels==label
    if mask.sum()<20000:
        raise ValueError('Check segmentation of source')
    return rgb,mask


def score(ref,pred):
    if not ref.any() or not pred.any():
        raise ValueError('Missing silhouette')
    return dict(iou=round(float((ref&pred).sum()/(ref|pred).sum()),4),
                missing=round(float((ref&~pred).sum()/ref.sum()),4),
                excess=round(float((pred&~ref).sum()/ref.sum()),4))


def run(config,folder):
    cfg=json.loads(config.read_text())
    packet=json.loads(Path(cfg['packet']).read_text())
    ref=packet['reference']
    src=Path(ref['path'])
    if hashlib.sha256(src.read_bytes()).hexdigest()!=ref['sha256']:
        raise ValueError('Concept hash mismatch')
    img=cv2.imread(str(src))
    img=cv2.resize(img,(cfg['sheet_width'],round(img.shape[0]*cfg['sheet_width']/img.shape[1])),interpolation=cv2.INTER_AREA)
    rows=[]
    report={'source':ref['sha256'],'approved':False,'views':{}}
    for view,center in cfg['views'].items():
        source,a=drawing(img,center,cfg['head_y'],cfg['sole_y'])
        render=cv2.imread(str(folder/(view+'.png')),cv2.IMREAD_UNCHANGED)
        if render is None or render.shape!=(624,624,4):
            raise ValueError(f'Expected transparent 624px square for {view}')
        b=render[:,:,3]>=128
        report['views'][view]=score(a,b)
        overlay=np.full_like(source,(42,32,24))
        overlay[a&b]=(164,156,141)
        overlay[a&~b]=(89,120,249)
        overlay[b&~a]=(230,211,61)
        source[~a]=245
        render[~b,:3]=245
        row=np.hstack([v[:,94:530] for v in (source,render[:,:,:3],overlay)])
        rows.append(row)
    header=np.full((62,1308,3),(42,32,24),np.uint8)
    for label,x in [('REVISION 02',65),('EXPORTED GLB',490),('Missing',895),('Extra',1100)]:
        cv2.putText(header,label,(x,42),cv2.FONT_HERSHEY_SIMPLEX,.86,
                    (89,120,249) if label=='Missing' else (230,211,61) if label=='Extra' else (244,244,244),2,cv2.LINE_AA)
    cv2.imwrite(str(folder/'source-review.jpg'),np.vstack([header,*rows]))
    (folder/'silhouette.json').write_text(json.dumps(report,indent=2))
    print(report['views'])


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
