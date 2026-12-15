import numpy as np, shapely, sys
from shapely.geometry import Polygon, Point
from shapely.affinity import rotate, translate
from scipy import ndimage
C,R=28.,float(sys.argv[1]); rp=C/2; ri=C-R; n=int(sys.argv[2]); NI=int(sys.argv[3]); L=72.
al=np.arccos((C*C+R*R-rp*rp)/(2*C*R)); be=np.arccos((C*C+rp*rp-R*R)/(2*C*rp)); de=be-al
def tro(q,th,m=80):
    t=np.linspace(0,th,m); x=C*np.cos(t)-q*np.cos(2*t); y=C*np.sin(t)-q*np.sin(2*t); return np.hypot(x,y),abs(np.arctan2(y,x))
pr,pa=tro(rp,be); ir,ia=tro(R,al)
print('alpha,beta,delta',*np.degrees([al,be,de]),'power flank',pr[0],pr[-1],np.degrees(pa[-1]),'idler',ir[0],ir[-1],np.degrees(ia[-1]))
aR=(np.pi/n-de)/2/ (1) /2*2/2 if 0 else (np.pi/n-de*2)/4+0.0   # tip half angle: equal crest arcs
aR=(2*np.pi/n-2*de)/4; ar=aR+de
def ring(o,i,ho,hi,fr,fa,ccw):  # tooth: half-angle ho at outer, hi at inner
    P=[]
    for k in range(n):
        c=2*np.pi*k/n; P+=[(o,c+q) for q in np.linspace(-ho,ho,80)]
        P+=list(zip(fr,c+fa))[1:]
        P+=[(i,c+q) for q in np.linspace(hi,2*np.pi/n-hi,80)][1:]
        P+=list(zip(fr[::-1],c+2*np.pi/n-fa[::-1]))[1:-1]
    P=np.array(P); return Polygon(np.c_[P[:,0]*np.cos(P[:,1]),P[:,0]*np.sin(P[:,1])])
A0=ring(R,rp,aR,ar,pr[::-1],ar-pa[::-1],1)           # power: tip aR at R, ar at rp
gi,go=aR,ar; h=np.pi/n
B0=ring(rp,ri,h-go,h-gi,ir[::-1],h-gi-ia[::-1],1)    # idler tooth
print('valid',A0.is_valid,B0.is_valid,A0.area,B0.area,'crest deg',np.degrees(2*aR),np.degrees(2*(h-go)))
def pair(q): return rotate(A0,np.degrees(q),origin=(0,0)), translate(rotate(B0,180+180/n-np.degrees(q),origin=(0,0)),C,0)
print('max overlap',max((lambda a,b:a.intersection(b).area)(*pair(q)) for q in np.linspace(0,np.pi,90)))
bore=Point(0,0).buffer(R,256).union(Point(C,0).buffer(rp,256))
if NI==2: bore=bore.union(Point(-C,0).buffer(rp,256))
Af=bore.area-A0.area-NI*B0.area
print('fluid mm2',Af,'mL/rev',Af*L/1000)
h_=.25;DZ=.2; nz=int(2.4*L/DZ); X,Y=np.meshgrid(np.arange(-R-1 if NI==1 else -C-rp-1,C+rp+1,h_),np.arange(-R-1,R+1,h_),indexing='ij')
bm=shapely.contains_xy(bore,X,Y); v=np.zeros(X.shape+(nz,),bool)
for d in (.3,):
    for k in range(nz):
        A,B=pair(2*np.pi*k*DZ/L); v[:,:,k]=bm&~shapely.contains_xy((A.union(B) if NI==1 else A.union(B).union(rotate(B,180,origin=(0,0)))).buffer(d),X,Y)
    lab,m=ndimage.label(v); sl=ndimage.find_objects(lab)
    print(d,[(int((lab[s]==i+1).sum()*h_*h_*DZ),round(s[2].start*DZ/L,2),round(s[2].stop*DZ/L,2)) for i,s in enumerate(sl) if (lab[s]==i+1).sum()>1500])
x=lambda r,a:(r*np.cos(a),r*np.sin(a))
for nm,(fr,fa) in dict(power=(pr,-pa),idler=(ir,ia)).items():
    px,py=x(fr,fa); dx,dy=np.gradient(px),np.gradient(py)
    for LL in(60,72,80):
        k=2*np.pi/LL; N=np.stack([dy,-dx,dy*k*py+dx*k*px],1); N/=np.linalg.norm(N,axis=1)[:,None]; print(nm,LL,'overhang max',np.degrees(np.arcsin(abs(N[2:,2]).max())).round(1))
