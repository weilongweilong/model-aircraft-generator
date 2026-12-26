"""Millimetres, degrees and dimensionless coefficients. X increases aft."""
import math
from .airfoils import FOILS, section

MOUNTS = ['上单翼 · High wing','中单翼 · Mid wing','下单翼 · Low wing']
DEFAULT = dict(foil='2412',span=1400.,root=240.,mount=0,dihedral=3.,sweep=6.,taper=.65)
# key -> (title, default, lower, upper)
COEF = {
    'armB':('尾臂 / 翼展 · Arm / span',.38,.18,.9), 'armC':('尾臂 / 平均气动弦 · Arm / MAC',2.65,1,8),
    'vh':('平尾容量系数 · Tailplane volume coeff.',.52,.15,1.5), 'vv':('垂尾容量系数 · Fin volume coeff.',.036,.01,.15),
    'arH':('平尾展弦比 · Tailplane AR',4.2,1.5,10), 'arV':('垂尾展弦比 · Fin AR',1.55,.5,4),
    'th':('平尾梢根比 · Tailplane taper',.62,.15,1.3), 'tv':('垂尾梢根比 · Fin taper',.4,.15,1.3),
    'sh':('平尾前缘后掠角 ° · Tail LE sweep °',10,0,40), 'sv':('垂尾前缘后掠角 ° · Fin LE sweep °',29,0,50),
    'noseB':('机头长 / 翼展 · Nose / span',.25,.06,.5), 'noseC':('机头长 / 平均气动弦 · Nose / MAC',1.05,.3,3),
    'heightC':('机头高 / 根弦 · Height / root chord',.42,.1,1), 'heightB':('机头高 / 翼展 · Height / span',.056,.015,.2),
    'wh':('机头宽高比 · Nose width / height',.76,.25,2), 'peak':('最宽处距前缘 / 机头长 · Offset / nose',.16,0,.8),
    'eta':('平尾动压比 η · Tail dynamic pressure ratio',.90,.45,1.3), 'wash':('下洗梯度 dε/dα · Downwash gradient',.35,0,.85),
    'body':('机身焦点前移 / 平均弦 · Shift / MAC',.025,0,.2), 'cap':('圆尖长度 / 梢弦 · Cap / tip chord',.105,.04,.28),
    'hatchFrac':('舱盖长 / 机头长 · Hatch / nose',.70,.25,.89), 'wallFrac':('壁厚 / 宽高较小值 · Wall / min(W,H)',.065,.015,.16),
    'ailSpan':('副翼长 / 半翼展 · Aileron / half-span',.45,.1,.85), 'ailChord':('副翼宽 / 局部弦长 · Aileron / chord',.23,.05,.5),
    'eleSpan':('升降舵长 / 半平尾展长 · Elev. / half-span',.78,.1,.95), 'eleChord':('升降舵宽 / 局部弦长 · Elev. / chord',.29,.05,.6),
    'rudSpan':('方向舵长 / 垂尾高 · Rudder / fin height',.80,.1,.95), 'rudChord':('方向舵宽 / 局部弦长 · Rudder / chord',.32,.05,.6)
}
OPTIONAL = {
    'dx':('主翼前缘至平尾前缘 · Wing LE to tail LE',10,12000),'nose':('机头至主翼前缘 · Nose to wing LE',10,6000),
    'bh':('平尾展长 · Tailplane span',20,6000),'ch':('平尾根弦长 · Tailplane root chord',8,2000),'th':('平尾梢弦/根弦 · Tailplane tip/root',.15,1.3),
    'cv':('垂尾根弦长 · Fin root chord',8,2000),'tv':('垂尾梢弦/根弦 · Fin tip/root',.15,1.3),'bv':('垂尾高度 · Fin height',10,4000),
    'height':('机头最大截面高度 · Max nose height',5,1500),'width':('机头最大截面宽度 · Max nose width',5,1500),
    'peak':('最宽截面至主翼前缘 · Widest to wing LE',0,6000),
    'ailL':('单侧副翼长度 · Aileron length',.5,3000), 'ailW':('副翼宽度 · Aileron width',.2,1500),
    'eleL':('单侧升降舵长度 · Elevator length',.5,3000), 'eleW':('升降舵宽度 · Elevator width',.2,2000),
    'rudL':('方向舵长度 · Rudder length',.5,4000), 'rudW':('方向舵宽度 · Rudder width',.2,2000)
}
BAY = {'wall':'电器舱壁厚 · Bay wall'}
OPTIONAL['hatchLength'] = ('舱盖长度 · Hatch length',1,6000)


def tan(angle):
    return math.tan(math.radians(angle))


def validate(v, label, low, high):
    if not isinstance(v,(float,int)) or not math.isfinite(v) or not low<=v<=high:
        raise ValueError(f'{label}　范围 / Range {low:g} – {high:g}')
    return v


def wing(b,c,t,sweep,vertical=False):
    s=b*c*(1+t)/2
    mac=2*c*(1+t+t*t)/(3*(1+t))
    y=(b if vertical else b/2)*(1+2*t)/(3*(1+t))
    return s,mac,y*tan(sweep)+mac/4


def tail(target,ar,t,b,c):
    if b is None and c is None:
        b=math.sqrt(ar*target)
    if b is None:
        b=2*target/(c*(1+t))
    if c is None:
        c=2*target/(b*(1+t))
    return b,c


def slope(ar,sweep,b,c,t):
    # Finite-wing lift curve slope (per radian), low Mach, half-chord sweep.
    t50=tan(sweep)+(t-1)*c/b
    return 2*math.pi*ar/(2+math.sqrt(4+ar*ar*(1+t50*t50)))


def bay_dimensions(nose,root,width,height,options,f):
    size=min(width,height)
    thickness=options.get('wall', min(max(f['wallFrac']*size,1.5),size*.14,nose*.065))
    validate(thickness,'电器舱壁厚 · Bay wall (mm)',.2,min(size*.24,nose*.18))
    # The shell spans the entire forebody. Only the lid ends ahead of the wing.
    end=nose-max(thickness,.025*nose)
    maximum=end-max(2*thickness,.065*nose)
    length=options.get('hatchLength',min(f['hatchFrac']*nose,maximum))
    validate(length,'舱盖长度 · Hatch length (mm)',max(3,4*thickness),maximum)
    return dict(start=0.,end=nose+root,wall=thickness,
                hatchStart=end-length,hatchEnd=end,hatchLength=length)


def control_dimensions(panels,options,f,width,height,dims):
    cuts=[]
    for index,(label,code,vertical,a,b) in enumerate(panels):
        key=('ail','ail','ele','ele','rud')[index]
        name=('左副翼 · Left aileron','右副翼 · Right aileron','左升降舵 · Left elevator','右升降舵 · Right elevator','方向舵 · Rudder')[index]
        extent=abs(b[2 if vertical else 1]-a[2 if vertical else 1])
        cap=min(f['cap']*b[3],extent*.18)
        # Keep both cut ends on the straight span, outside the fuselage.
        clearance=(.52*width if key=='ail' else .17*(height if vertical else width))
        inner=max(.012*extent,clearance)
        outer=extent-cap-.012*extent
        if outer-inner<=.5:
            raise ValueError(name+' 空间不足，请调整翼面或机身尺寸。 Insufficient clearance. Adjust the wing or fuselage dimensions.')
        length=options.get(key+'L',min(f[key+'Span']*extent,outer-inner))
        validate(length,name+' · 长度 / Length (mm)',.5,outer-inner+1e-8)
        start=outer-length
        chord=lambda t: a[3]+(b[3]-a[3])*t/extent
        local=chord((outer+start)/2)
        limit=.8*min(chord(start),chord(outer))
        depth=options.get(key+'W',min(f[key+'Chord']*local,limit))
        validate(depth,name+' · 宽度 / Width (mm)',.2,limit+1e-8)
        dims[key+'L']=length
        dims[key+'W']=depth
        cuts.append(dict(name=name,start=start,end=outer,width=depth))
    return cuts


def layout(foil,span,root,mount,dihedral,sweep,taper,opt=None,coef=None,custom=None):
    if (foil not in FOILS and foil!='dat') or mount not in (0,1,2):
        raise ValueError('请选择主翼翼型和主翼位置。 Select an airfoil and a wing position.')
    section(foil,custom)
    for v,label,a,b in [(span,'全翼展 · Wingspan',250,6000),(root,'翼根弦长 · Root chord',30,1500),
                        (dihedral,'单侧上反角 · Dihedral',-10,20),(sweep,'前缘后掠角 · LE sweep',-15,40),
                        (taper,'主翼梢弦/根弦 · Wing tip/root',.2,1.2)]:
        validate(v,label,a,b)
    o={k:validate(v,*OPTIONAL[k]) for k,v in (opt or {}).items() if k in OPTIONAL and v is not None}
    o.update({k:v for k,v in (opt or {}).items() if k in BAY and v is not None})
    f={k:validate((coef or {}).get(k,v),label,lo,hi) for k,(label,v,lo,hi) in COEF.items()}
    area,mac,xw=wing(span,root,taper,sweep)
    ar=span*span/area
    if not 3-1e-8<=ar<=22+1e-8:
        raise ValueError(f'主翼展弦比 {ar:.2f} 超出 3～22，请调整翼展或弦长。 Wing AR must be 3–22. Adjust span or chord.')
    tip=root*taper
    th=o.get('th',f['th'])
    tv=o.get('tv',f['tv'])
    arm=max(f['armB']*span,f['armC']*mac)
    for _ in range(70):
        bh,ch=tail(f['vh']*area*mac/arm,f['arH'],th,o.get('bh'),o.get('ch'))
        sh,_,xh=wing(bh,ch,th,f['sh'])
        dx=o.get('dx',xw+arm-xh)
        if 'dx' in o:
            target=dx+xh-xw
            if target<=0 or dx<=root:
                raise ValueError('平尾前缘应位于主翼根部后缘之后。 Move the tailplane behind the wing root trailing edge.')
            if abs(target-arm)>1e-6:
                arm=(arm+target)/2
                continue
        bv,cv=tail(f['vv']*area*span/arm,f['arV'],tv,o.get('bv'),o.get('cv'))
        sv,_,xv=wing(bv,cv,tv,f['sv'],True)
        vx=max(root+.06*mac,dx+xh-xv,dx+ch-cv)
        end=min(span,bh)/2
        gap=min(dx-root,dx+end*tan(f['sh'])-root-end*(tan(sweep)+2*(tip-root)/span))
        if gap>=(.001 if 'dx' in o else .14*mac):
            break
        if 'dx' in o:
            raise ValueError('主翼与平尾投影相交，请增大两前缘间距。 Wing and tail overlap. Increase the leading-edge spacing.')
        arm*=1.05
    else:
        raise ValueError('无法确定尾臂，请检查两前缘距离和尾翼尺寸。 Cannot resolve the tail arm. Check LE spacing and tail size.')
    for key,val in [('bh',bh),('ch',ch),('bv',bv),('cv',cv)]:
        validate(val,*OPTIONAL[key])
    nose=o.get('nose',max(f['noseB']*span,f['noseC']*mac,-span/2*tan(sweep)+.1*mac,
                          o.get('peak',0)*1.2))
    peak=o.get('peak',f['peak']*nose)
    if peak>=nose-1:
        raise ValueError('最宽截面距机头至少 1 mm，且不得超过主翼前缘。 Place the widest section at least 1 mm aft of the nose and at or ahead of the wing LE.')
    height=o.get('height',max(f['heightC']*root,f['heightB']*span))
    width=o.get('width',height*f['wh'])
    if width>=min(span,bh)*.95:
        raise ValueError('机头过宽，请检查宽度和翼展。 Nose too wide. Check the nose width and span.')
    # Share the same aft station with the actual vertical fin root.
    length=nose+vx+cv
    rz,ry=height/2,width/2
    zw=(.68,0.,-.68)[mount]*rz
    zt=.16*rz
    # Keep concentric elliptical stations around the specified maximum.
    xp=nose-peak
    aft=length-xp
    stations=[(xp*t,ry*r,rz*r,0.) for t,r in
              [(0,.04),(.03,.29),(.13,.57),(.39,.85),(.72,.97),(.92,.9975),(1,1)]]
    stations.extend((xp+aft*t,ry*r,rz*r,zt*z) for t,r,z in
                    [(.025,.998,0),(.125,.965,.02),(.27,.86,.08),(.5,.59,.36),
                     (.72,.34,.73),(.89,.19,.95),(.97,.12,1),(1,.045,1)])
    panels=[]
    for sign,label in ((-1,'左主翼 · Left wing'),(1,'右主翼 · Right wing')):
        panels.append((label,foil,False,(nose,0,zw,root),
            (nose+span/2*tan(sweep),sign*span/2,zw+span/2*tan(dihedral),tip)))
    for sign,label in ((-1,'左平尾 · Left tailplane'),(1,'右平尾 · Right tailplane')):
        panels.append((label,'0010',False,(nose+dx,0,zt,ch),
            (nose+dx+bh/2*tan(f['sh']),sign*bh/2,zt,ch*th)))
    panels.append(('垂尾 · Fin','0010',True,(nose+vx,0,zt,cv),
        (nose+vx+bv*tan(f['sv']),0,zt+bv,cv*tv)))
    aw=slope(ar,sweep,span,root,taper)*math.cos(math.radians(dihedral))**2
    ah=slope(bh*bh/sh,f['sh'],bh,ch,th)
    k=f['eta']*(1-f['wash'])*ah*sh/(aw*area)
    focus=(xw+k*(dx+xh))/(1+k)-f['body']*mac
    dims=dict(dx=dx,nose=nose,bh=bh,ch=ch,th=th,cv=cv,tv=tv,bv=bv,height=height,width=width,peak=peak)
    bay=bay_dimensions(nose,root,width,height,o,f)
    dims.update(hatchLength=bay['hatchLength'],wall=bay['wall'])
    controls=control_dimensions(panels,o,f,width,height,dims)
    return dict(dims=dims,area=area,tip=tip,ar=ar,mac=mac,sh=sh,sv=sv,arm=dx+xh-xw,
                focus=focus,length=length,stations=stations,panels=panels,cap=f['cap'],
                bay=bay,controls=controls)
