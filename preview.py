"""Render Aurora's featured page from synthetic data in an isolated directory."""
import argparse, os, shutil, sys, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parent

def cover(index):
    # Stand-in jackets only. Never read a real SD card.
    palettes=[('123456','67dfda','e9fff5'),('473865','f69b6c','fff1bd'),
              ('20254c','988ee7','f9d6aa'),('0c423e','52ae8d','f9efbb'),
              ('202b5d','6eabea','ffe6be'),('803a51','efa475','fff0cb'),
              ('453863','fe8884','fbecc6')]
    dark,sky,light=('#'+c for c in palettes[index%len(palettes)])
    im=Image.new('RGB',(320,320),sky)
    d=ImageDraw.Draw(im)
    x=225-index%5*34
    d.ellipse((x-50,33,x+50,133),light)
    for i in range(3):
        x=(index*61+97*i)%290
        d.rounded_rectangle((x-15,65+i*26,x+54,71+i*26),3,light)
    d.polygon([(0,125),(53,82),(131,163),(201,117),(315,196),(320,155),(320,320),(0,320)],dark)
    d.polygon([(0,152),(40,136),(84,156),(136,144),(200,176),(320,109),(320,320),(0,320)],light)
    d.rectangle((0,207,320,215),dark)
    for x in range(-30,340,80):
        d.rectangle((x,212,x+80,319),dark)
        d.rounded_rectangle((x+7,223,x+73,382),33,light)
    for x in range(20,285,70):
        d.rounded_rectangle((x,172,x+68,205),7,dark)
        for j in range(3):d.rectangle((x+9+j*18,180,x+21+j*18,191),sky)
        d.rectangle((x+3,196,x+65,199),'#ff8360')
    return im

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--font',type=Path)
    parser.add_argument('--output',type=Path,default=Path('preview.png'))
    args=parser.parse_args()
    dest=args.output.resolve()
    if dest.exists():parser.error('Output exists. Choose another --output.')
    fonts=[args.font] if args.font else [Path(x) for x in (
        'C:/Windows/Fonts/msyhbd.ttc','/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        '/System/Library/Fonts/PingFang.ttc')]
    font=next((p.resolve() for p in fonts if p.is_file()),None)
    if font is None:parser.error('Pass --font with a CJK TrueType or TTC file.')
    src=ROOT/'Aurora'
    os.environ['AURORA_HOST_TEST']='1'
    orig=Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)
        shutil.copy(src/'ui.py',target/'ui.py')
        shutil.copy(src/'db.example.json',target/'db.json')
        (target/'art').mkdir()
        for i in range(15):cover(i).save(target/'art'/f'{i}.jpg',quality=95)
        sys.path[:0]=[tmp,str(src)]
        try:
            import ui
            ui.font=lambda n:ImageFont.truetype(str(font),n)
            ui.status=('10:08','up',8,88,'Discharging')
            with dest.open('xb') as stream:ui.draw().save(stream,format='PNG')
        finally:os.chdir(orig)
    print(dest)

if __name__=='__main__':main()
