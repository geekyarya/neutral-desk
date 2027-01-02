import math, random
from PIL import Image, ImageDraw, ImageFont, ImageFilter
DEV="assets/fonts/NotoSansDevanagari-Bold.ttf"; LAT="assets/fonts/NotoSans-Bold.ttf"
NAVY=(12,20,44); RED=(208,24,36); YEL=(255,206,40); WHITE=(255,255,255)
F=lambda p,s: ImageFont.truetype(p,s)

def bg(w,h,seed=3):
    im=Image.new("RGB",(w,h),NAVY); px=im.load()
    for y in range(h):
        for x in range(w):
            t=x/w*0.35+y/h*0.25
            px[x,y]=(int(NAVY[0]+30*t),int(NAVY[1]+18*t),int(NAVY[2]+50*t))
    d=ImageDraw.Draw(im,"RGBA"); r=random.Random(seed)
    for _ in range(26):  # faint diagonal streaks (pace)
        x=r.randint(-w//4,w); y=r.randint(0,h); L=r.randint(w//8,w//3)
        d.line([(x,y),(x+L,y-L*0.35)],fill=(255,255,255,r.randint(8,22)),width=r.randint(3,9))
    return im

def ball(size,col=RED):
    s=size*3; im=Image.new("RGBA",(s,s),(0,0,0,0)); d=ImageDraw.Draw(im)
    d.ellipse([0,0,s-1,s-1],fill=col+(255,))
    seam=Image.new("RGBA",(s,s),(0,0,0,0)); sd=ImageDraw.Draw(seam)
    cream=(245,235,210,255)
    for k in (-1,1):   # two curved seams, stitched on both sides
        cx=s/2+k*s*0.78
        sd.arc([cx-s*0.62,-s*0.05,cx+s*0.62,s*1.05],0,360,fill=cream,width=s//55)
    for k in (-1,1):
        for i in range(-6,7):
            y=s/2+i*s*0.062
            dx=s*0.78-math.sqrt(max(0,(s*0.62*1.05)**2*(1-((y-s/2)/(s*0.55))**2)))  # seam x at this y
            x=s/2+k*(s*0.78-math.sqrt(max(0,(s*0.62)**2-(y-s/2)**2*(0.62/0.55)**2)))
            sd.line([(x-s*0.035,y),(x+s*0.035,y)],fill=cream,width=s//100)
    mask=Image.new("L",(s,s),0); ImageDraw.Draw(mask).ellipse([0,0,s-1,s-1],fill=255)
    seam.putalpha(Image.composite(seam.getchannel("A"),Image.new("L",(s,s),0),mask))
    im.alpha_composite(seam)
    hi=Image.new("RGBA",(s,s),(0,0,0,0)); ImageDraw.Draw(hi).ellipse([s*0.14,s*0.08,s*0.5,s*0.38],fill=(255,255,255,60)); im.alpha_composite(hi.filter(ImageFilter.GaussianBlur(s//22)))
    ImageDraw.Draw(im).ellipse([0,0,s-1,s-1],outline=(40,0,0,255),width=s//45)
    return im.resize((size,size),Image.LANCZOS)

def outlined(d,xy,text,font,fill,stroke,sw,anchor="mm"):
    d.text(xy,text,font=font,fill=fill,stroke_width=sw,stroke_fill=stroke,anchor=anchor)

def avatar(path,S=800):
    im=bg(S,S,5).convert("RGBA"); d=ImageDraw.Draw(im)
    d.ellipse([S*0.06,S*0.06,S*0.94,S*0.94],outline=YEL,width=S//50)
    b=ball(int(S*0.34)); im.alpha_composite(b,(int(S*0.33),int(S*0.09)))
    d=ImageDraw.Draw(im)
    outlined(d,(S/2,S*0.60),"बकैती",F(DEV,int(S*0.30)),YEL,(0,0,0),S//70)
    d.rounded_rectangle([S*0.24,S*0.74,S*0.76,S*0.84],radius=S//40,fill=RED)
    d.text((S/2,S*0.79),"BAKAITI",font=F(LAT,int(S*0.075)),fill=WHITE,anchor="mm")
    im.convert("RGB").save(path,quality=95)

def banner(path,W=2560,H=1440):
    im=bg(W,H,9).convert("RGBA"); d=ImageDraw.Draw(im,"RGBA")
    cx,cy=W/2,H/2     # safe area for all devices: 1546 x 423 centre
    b=ball(520); im.alpha_composite(b,(int(cx-1030),int(cy-260)))
    b2=ball(260,(255,255,255)); 
    d=ImageDraw.Draw(im)
    outlined(d,(cx+90,cy-20),"बकैती",F(DEV,380),YEL,(0,0,0),14)
    d.rounded_rectangle([cx-470,cy+125,cx+650,cy+225],radius=24,fill=RED)
    d.text((cx+90,cy+176),"बब्बर की बकैती",font=F(DEV,84),fill=WHITE,anchor="mm")
    d.text((cx+90,cy-335),"CRICKET DEBATES  ·  BOTH SIDES",font=F(LAT,44),fill=(200,210,235),anchor="mm")
    d.polygon([(0,H),(0,H-120),(W,H-260),(W,H)],fill=(208,24,36,40))
    im.convert("RGB").save(path,quality=94)
avatar("assets/brand/profile.png"); banner("assets/brand/banner.png")
