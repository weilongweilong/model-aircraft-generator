"""Fusion feature creation. No dependencies outside the Fusion distribution."""
import json
import math
import adsk.core as ac
import adsk.fusion as af
from .layout import layout, section, MOUNTS

TAG = 'AeroFormRC_v1'
KEY = 'inputs'
BODY_NAMES = ('机身 · Fuselage','左主翼 · Left wing','右主翼 · Right wing','左平尾 · Left tailplane','右平尾 · Right tailplane','垂尾 · Fin',
              '电器舱盖 · Equipment hatch','左副翼 · Left aileron','右副翼 · Right aileron','左升降舵 · Left elevator','右升降舵 · Right elevator','方向舵 · Rudder')


def point(x, y, z):
    return ac.Point3D.create(x/10, y/10, z/10)


def check_feature(feature, label):
    if not feature or feature.healthState == af.FeatureHealthStates.ErrorFeatureHealthState:
        msg = feature.errorOrWarningMessage if feature else ''
        raise RuntimeError(label+' 建模失败。 Feature failed. '+msg)
    if feature.bodies.count != 1 or not feature.bodies.item(0).isSolid:
        raise RuntimeError(label+' 未形成封闭实体。 A closed solid could not be created.')
    feature.name = label
    return feature.bodies.item(0)


def make_sketch(comp, base, offset, label):
    if abs(offset) > 1.e-6:
        planes = comp.constructionPlanes
        inp = planes.createInput()
        inp.setByOffset(base, ac.ValueInput.createByReal(offset/10))
        base = planes.add(inp)
        base.name = label+' · 截面基准 / Section plane'
        base.isLightBulbOn = False
    sk = comp.sketches.add(base)
    sk.name = label
    return sk


def profile(sk):
    sk.isLightBulbOn = False
    if sk.profiles.count != 1:
        raise RuntimeError(sk.name+' 截面应为单个闭合区域。 The section must have one closed profile.')
    return sk.profiles.item(0)


def foil_profile(comp, name, code, vertical, station, custom=None, coordinates=None):
    x,y,z,c = station
    base = comp.xYConstructionPlane if vertical else comp.xZConstructionPlane
    sk = make_sketch(comp, base, z if vertical else y, name)
    coordinates = coordinates or section(code,custom)
    le = len(coordinates)//2
    def fit(points, first=None):
        pts = ac.ObjectCollection.create()
        if first:
            pts.add(first)
        for u,w in points:
            pt = point(x+c*u, y+c*w, z) if vertical else point(x+c*u, y, z+c*w)
            pts.add(sk.modelToSketchSpace(pt))
        return sk.sketchCurves.sketchFittedSplines.add(pts)
    sk.isComputeDeferred = True
    try:
        # An explicit LE vertex keeps all loft sections registered nose-to-nose.
        upper = fit(coordinates[:le+1])
        lower = fit(coordinates[le+1:],upper.endSketchPoint)
        sk.sketchCurves.sketchLines.addByTwoPoints(lower.endSketchPoint,upper.startSketchPoint)
    finally:
        sk.isComputeDeferred = False
    return profile(sk)


def fuse_profile(comp, i, station):
    x,a,b,z = station
    sk = make_sketch(comp, comp.yZConstructionPlane, x, f'机身 / Fuselage · {i+1:02d}')
    sk.sketchCurves.sketchEllipses.add(*[sk.modelToSketchSpace(p) for p in (
        point(x,0,z), point(x,0,z+b), point(x,a,z))])
    return profile(sk)


def loft(comp, label, profiles):
    lofts = comp.features.loftFeatures
    inp = lofts.createInput(af.FeatureOperations.NewBodyFeatureOperation)
    inp.isSolid = True
    for p in profiles:
        inp.loftSections.add(p)
    return check_feature(lofts.add(inp), label)


def tip_sections(comp,panel,begin,outer_profile,custom):
    label,code,vertical,a,b = panel
    points = section(code,custom)
    n = len(points)//2
    hi,lo = points[n//2][1],points[n+n//2][1]
    mid,radius = (hi+lo)/2,(hi-lo)/2
    profiles = []
    # The last station stays at full design span. A small finite section avoids
    # a singular pole, especially for thin cambered DAT profiles.
    minimum = min(.08,max(.008,.45/b[3]))
    for i,t in enumerate((1.,.961,.80,.55,.25)):
        at = begin+(1-begin)*t
        x,y,z,c = (u+(v-u)*at for u,v in zip(a,b))
        scale = math.sqrt(max(1-t*t,minimum**2))
        shift = c*(1-scale)
        station = (x+shift/2,y+(mid*shift if vertical else 0),
                   z+(0 if vertical else mid*shift),c*scale)
        blend = t*t
        coords = []
        for j,(u,v) in enumerate(points):
            uo = min(1.,max(0.,u))
            sign = 1 if j<n else -1
            voval = mid+sign*radius*math.sqrt(4*uo*(1-uo))
            if j in (0,2*n):
                uo = 1.
                voval = mid+sign*.0012
            coords.append((u+(uo-u)*blend,v+(voval-v)*blend))
        profiles.append(foil_profile(comp,label+f' · 圆梢 / Tip {i+1}',code,vertical,
                                     station,coordinates=coords))
    return profiles+[outer_profile]


def join(comp, target, others, label):
    tools = ac.ObjectCollection.create()
    for body in others:
        tools.add(body)
    ops = comp.features.combineFeatures
    inp = ops.createInput(target,tools)
    inp.operation = af.FeatureOperations.JoinFeatureOperation
    inp.isKeepToolBodies = False
    return check_feature(ops.add(inp),label)


def split(comp, body, cutter, label):
    ops = comp.features.splitBodyFeatures
    feature = ops.add(ops.createInput(body,cutter,False))
    feature.name = label
    if feature.bodies.count != 2 or any(not b.isSolid for b in feature.bodies):
        raise RuntimeError(label+' 分割失败。 Expected two closed solids.')
    return list(feature.bodies)


def trim_root(comp, wing, fuselage, label):
    # Trim before shelling: cutting against an already hollow body would
    # leave an isolated piece of the wing inside the electronics bay.
    tools = ac.ObjectCollection.create()
    tools.add(fuselage)
    ops = comp.features.combineFeatures
    inp = ops.createInput(wing,tools)
    inp.operation = af.FeatureOperations.CutFeatureOperation
    inp.isKeepToolBodies = True
    feature = ops.add(inp)
    feature.name = label+' · 贴合机身 / Fit root'
    # A retained tool can be listed in the feature result as well.
    result = [b for b in feature.bodies if b != fuselage]
    if len(result) != 1 or not result[0].isSolid or result[0].lumps.count != 1:
        raise RuntimeError(label+' 翼根修剪失败。 The trimmed wing must be a single solid.')
    return result[0]


def hollow(comp, body, spec):
    bay = spec['bay']
    planes = comp.constructionPlanes
    pin = planes.createInput()
    pin.setByOffset(comp.yZConstructionPlane,ac.ValueInput.createByReal(bay['end']/10))
    plane = planes.add(pin)
    plane.name = '主翼根部后缘基准 · Wing root TE plane'
    plane.isLightBulbOn = False
    front,tail = sorted(split(comp,body,plane,'主翼后缘处分段 · Split at wing TE'),
                        key=lambda b:b.preciseBoundingBox.minPoint.x)
    # Remove only the rear cut face. Leave the nose closed and offset it
    # together with the whole skin, then reattach the unmodified aft body.
    rear = ac.ObjectCollection.create()
    for face in front.faces:
        if (face.geometry.surfaceType == ac.SurfaceTypes.PlaneSurfaceType and
                abs(face.pointOnFace.x*10-bay['end']) < .001):
            rear.add(face)
    if rear.count != 1:
        raise RuntimeError('未找到主翼根部后缘处的机身截面。 Fuselage section at the wing trailing edge is missing.')
    shells = comp.features.shellFeatures
    hollow_input = shells.createInput(rear,False)
    hollow_input.insideThickness = ac.ValueInput.createByReal(bay['wall']/10)
    try:
        shell = check_feature(shells.add(hollow_input),'机头至主翼后缘 · Shell to wing TE')
    except RuntimeError as exc:
        raise RuntimeError('抽壳失败，请减小壁厚或增大机身截面。 Shell failed. Reduce wall thickness or enlarge the fuselage section.') from exc
    return join(comp,shell,[tail],'封闭电器舱 · Close equipment bay')


def extrude_tool(comp, region, reach, label, solid=True):
    ops = comp.features.extrudeFeatures
    inp = ops.createInput(region,af.FeatureOperations.NewBodyFeatureOperation)
    inp.isSolid = solid
    inp.setSymmetricExtent(ac.ValueInput.createByReal(reach/10),False)
    feat = ops.add(inp)
    feat.name = label+' · 分割工具 / Split tool'
    return feat.bodies.item(0)


def cut_hatch(comp,body,spec):
    bay = spec['bay']
    x0,L = bay['hatchStart'],bay['hatchLength']
    w = spec['dims']['width']
    def top(x):
        # Use the actual crown of this body, even when an old design is
        # present during regeneration or the user has hidden other parts.
        ray = ac.InfiniteLine3D.create(point(x,0,0),ac.Vector3D.create(0,0,1))
        heights = []
        for face in body.faces:
            if face.geometry.surfaceType == ac.SurfaceTypes.NurbsSurfaceType:
                heights.extend(p.z*10 for p in ray.intersectWithSurface(face.geometry))
        if not heights:
            raise RuntimeError('无法确定舱盖与机身的交线。 Cannot locate the hatch edge. Check the hatch size.')
        return max(heights)

    z0,z1 = top(x0),top(bay['hatchEnd'])
    drop = min(.135*L,.36*(z0+z1))
    # A single shallow arc with finite end slopes, extended beyond both
    # intersections so that the split tool passes cleanly through the skin.
    def curve(u):
        return z0+(z1-z0)*u-4*drop*u*(1-u)
    sk = make_sketch(comp,comp.xZConstructionPlane,0,'舱盖切割曲线 · Hatch profile')
    pts = ac.ObjectCollection.create()
    for i in range(-2,19):
        u = i/16
        pts.add(sk.modelToSketchSpace(point(x0+u*L,0,curve(u))))
    spline = sk.sketchCurves.sketchFittedSplines.add(pts)
    sk.isLightBulbOn = False
    tool = extrude_tool(comp,comp.createOpenProfile(spline,False),w,'电器舱盖 · Equipment hatch',False)
    parts = split(comp,body,tool,'舱盖曲面分割 · Split hatch')
    comp.features.removeFeatures.add(tool).name = '移除舱盖分割曲面 · Remove hatch tool'
    return sorted(parts,key=lambda b:b.boundingBox.maxPoint.x,reverse=True)


def cut_control(comp,body,panel,cut):
    label,code,vertical,a,b = panel
    axis = 2 if vertical else 1
    extent = abs(b[axis]-a[axis])
    plane = comp.xZConstructionPlane if vertical else comp.xYConstructionPlane
    sk = make_sketch(comp,plane,0,cut['name']+' · 铰链线与端部 / Hinge and ends')
    points = []
    for t,depth in ((cut['start'],cut['width']),(cut['end'],cut['width']),
                    (cut['end'],-.1*a[3]),(cut['start'],-.1*a[3])):
        x,y,z,c = (u+(v-u)*t/extent for u,v in zip(a,b))
        p = point(x+c-depth,0,z) if vertical else point(x+c-depth,y,0)
        points.append(sk.modelToSketchSpace(p))
    lines = sk.sketchCurves.sketchLines
    first = lines.addByTwoPoints(points[0],points[1])
    last = first
    for p in points[2:]:
        last = lines.addByTwoPoints(last.endSketchPoint,p)
    lines.addByTwoPoints(last.endSketchPoint,first.startSketchPoint)
    reach = max(abs(a[2]),abs(b[2]))+max(a[3],b[3])+5
    tool = extrude_tool(comp,profile(sk),reach,cut['name'])
    parts = split(comp,body,tool,cut['name']+' · 分割后缘 / Split trailing edge')
    comp.features.removeFeatures.add(tool).name = '移除工具 / Remove tool · '+cut['name']
    def span(body):
        box = body.preciseBoundingBox
        return box.maxPoint.asArray()[axis]-box.minPoint.asArray()[axis]
    return sorted(parts,key=span,reverse=True)


def build(d, params):
    spec = layout(**params)
    comp = d.rootComponent
    tl = d.timeline
    start = tl.count
    body = loft(comp, '机身 · Fuselage', [fuse_profile(comp,i,s) for i,s in enumerate(spec['stations'])])
    bodies = [body]
    for label,code,vertical,a,b in spec['panels']:
        axis = 2 if vertical else 1
        extent = abs(b[axis]-a[axis])
        cap = min(spec['cap']*b[3], extent*.18)
        begin = 1-cap/extent
        station = tuple(u+(v-u)*begin for u,v in zip(a,b))
        pa = foil_profile(comp,label+' · 根部 / Root',code,vertical,a,params.get('custom'))
        pb = foil_profile(comp,label+' · 圆梢起点 / Tip base',code,vertical,station,params.get('custom'))
        straight = loft(comp,label+' · 主体 / Panel',[pa,pb])
        # Loft the short cap independently so its curvature cannot deform the
        # straight tapered portion. Only this cap joins its own panel.
        profiles = tip_sections(comp,(label,code,vertical,a,b),begin,pb,params.get('custom'))
        cap_body = loft(comp,label+' · 圆滑翼尖 / Round tip',profiles)
        feature_body = join(comp,straight,[cap_body],label+' · 完整翼面 / Join tip')
        bodies.append(feature_body)
    for i in (1,2):
        bodies[i] = trim_root(comp,bodies[i],body,BODY_NAMES[i])
    bodies[0] = hollow(comp,body,spec)
    stats = dict(focus=spec['focus'])
    bodies[0],lid = cut_hatch(comp,bodies[0],spec)
    bodies.append(lid)
    for i,(panel,cut) in enumerate(zip(spec['panels'],spec['controls']),1):
        bodies[i],movable = cut_control(comp,bodies[i],panel,cut)
        bodies.append(movable)
    name = '航模 / Model aircraft · {} · {:g} mm'.format(MOUNTS[params['mount']],params['span'])
    count = tl.count - start
    last = tl.item(tl.count-1).entity
    last.attributes.add(TAG, KEY, json.dumps(dict(params=params,count=count,stats=stats,version=5)))
    group = tl.timelineGroups.add(start, tl.count-1)
    group.name = name
    group.isCollapsed = True
    return bodies, stats


def previous(d):
    if not d or d.designType != af.DesignTypes.ParametricDesignType:
        raise ValueError('请打开启用设计历史记录的零件或混合设计。 Open a part or hybrid design with design history enabled.')
    if not d.isRootComponentActive:
        raise ValueError('请先激活设计的根组件。 Activate the root component.')
    tl = d.timeline
    if tl.markerPosition != tl.count:
        raise ValueError('请将历史标记移到时间轴末尾。 Move the timeline marker to the end.')
    attrs = d.findAttributes(TAG, KEY)
    if not attrs:
        return None, None
    if len(attrs) != 1:
        raise ValueError('检测到多个航模，请在新的设计中生成。 Multiple aircraft found. Use a new design.')
    data = json.loads(attrs[0].value)
    feat = attrs[0].parent
    group = feat.timelineObject.parentGroup
    if not group or group.count != data['count'] or group.item(group.count-1).entity != feat:
        raise ValueError('航模特征组已改变，请在新设计中生成。 The aircraft group was modified. Use a new design.')
    end = group.index if group.isCollapsed else feat.timelineObject.index
    if end != tl.count-1:
        raise ValueError('航模组后有其他特征，请在新设计中生成。 Later features may depend on the aircraft. Use a new design.')
    params = data['params']
    if data.get('version',1) < 4:
        # The old bay length no longer constrains the shell. Retain that
        # dimension as the lid length, separately from the new fixed extent.
        opt = params.get('opt',{})
        coef = params.get('coef',{})
        if 'bayLength' in opt:
            opt['hatchLength'] = opt.pop('bayLength')
        if 'bayFrac' in coef:
            coef['hatchFrac'] = coef.pop('bayFrac')
    return params, group


def regenerate(d, params):
    old, group = previous(d)
    if group:
        group.isCollapsed = True
    result = build(d, params)
    if group and not group.deleteMe(True):
        raise RuntimeError('无法替换旧航模。 Could not replace the previous aircraft.')
    # Fusion copies names to the split result until both objects are renamed.
    for body in result[0]:
        body.name = '航模分件 · Aircraft part'
    for body,name in zip(result[0],BODY_NAMES):
        body.name = name
    return result
