"""Size sensitivity of a supported taper envelope beside one tangent root.

The machined cylinder, root and shoulder move together. Work in the local
direction going from the most demanding end of the finished cone toward
the other end. In this direction the cone increases the stock at slope m.
"""
from math import isclose
from process_chain import fmt, number, pair, require, sqrt_interval
from process_printed_chain import m_deviation


def _stock(d,kind):
    v=number(d)
    t=number(m_deviation(d,kind))
    require(v>t,'尺寸偏差超出基本长度')
    return v-t,v+t


def _position(result,station,direction,face):
    rows=[r for r in result['planes'] if r['face']==face and r['station_mm']==station]
    require(len(rows)==1,'轴肩测量路径不明确')
    row=rows[0]
    a=number(row['product_station_mm'])
    return sorted(direction*(a+row['normal']*number(g)) for g in row['range_mm'])


def _association(profile,cone,row,diameters,radii,sizes):
    walls={v['face']:v for v in profile['profile']}
    segment,=[s for s in profile['segments'] if s.get('wall_face')==row['face']]
    sign=1 if row['side']=='outer' else -1
    start,stop=map(number,cone['product_interval_mm'])
    d,e=map(number,cone['cone_diameters_mm'])
    if sign*(d-e)>0:
        direction=1
    else:
        direction=-1
        d,e=e,d
        start,stop=-stop,-start
    lo,hi=sorted(direction*number(x) for x in segment['ends'])
    roots=[walls[j] for j in segment['members'] if walls[j]['kind']==4005]
    require(len(roots)==1 and len(segment['members'])==2,'需按具体轮廓分别复核多个过渡部位')
    root=roots[0]
    announced=[v for v in radii['verified'] if root['face'] in v['members']]
    require(radii['complete'] and len(announced)==1,'根部圆角与实际半径标注未对应')
    callout=announced[0]
    size,=[s for s in sizes if s['kind']=='radius' and s['name']==callout['name']]
    diameter=number(row['printed_mm'])
    radius=number(size['printed_mm'])
    a,b=sorted((direction*number(x),number(y)) for x,y in (root['start'],root['stop']))
    required_height=diameter/2+sign*radius
    require(a==(lo,required_height) and b==(lo+radius,diameter/2) and
            (direction*number(root['center'][0]),number(root['center'][1]))==(b[0],a[1]),
            '限制端没有与粗车直径相切的同向根部圆角')
    adjacent=[s for s in diameters if s['side']==row['side'] and s['ends']==s['straight'] and
              max(direction*number(x) for x in s['ends'])==lo]
    require(len(adjacent)==1,'相邻轴段还有影响锥段余量的过渡面')
    prev=adjacent[0]
    first=min(direction*number(x) for x in prev['ends'])
    previous,=[s for s in profile['segments'] if s.get('wall_face')==prev['face']]
    def plane_at(span, station):
        ids=[f for f in span['planes'] if walls[f]['kind']==4001
             and direction*number(walls[f]['start'][0])==station]
        require(len(ids)==1,'相邻圆柱与被测肩面不唯一')
        return ids[0]
    faces=[plane_at(previous,first),plane_at(segment,lo),plane_at(segment,hi)]
    require(faces[1]==plane_at(previous,lo),'同轴向位置的两个面不是同一轴肩')
    return direction,sign,start,stop,d,e,lo,hi,first,prev,callout,size,faces


def root_sensitivity(profile,cone,row,diameters,radii,sizes,axial):
    data=_association(profile,cone,row,diameters,radii,sizes)
    direction,sign,start,stop,d,e,lo,hi,first,prev,callout,size,faces=data
    diameter=_stock(row['printed_mm'],'linear')
    previous=_stock(prev['printed_mm'],'linear')
    root=_stock(size['printed_mm'],'corner')
    m=sign*(d-e)/(2*(stop-start))
    require(m>0,'成品锥面直径变化方向有误')
    # At t = r*(1-m/sqrt(1+m^2)) from the shoulder the two slopes match.
    # The minimum equals signed radial end difference + m*offset
    # + r*(1+m-sqrt(1+m^2)). Both coefficients are nonnegative.
    low,high=sqrt_interval(1+m*m)
    kmin,kmax=1+m-high,1+m-low
    require(kmin>0,'无法界定极小锥度的余量')
    qmid=number(row['printed_mm'])
    rmid=number(size['printed_mm'])
    nominal=sign*(qmid-d)/2+m*(lo-start)
    require(isclose(float(nominal+rmid*kmin),cone['radial_minimum_mm'],abs_tol=.000001),
            '独立解析值与完整名义轮廓的最薄位置不符')
    a,b=sorted(sign*(v-d)/2 for v in diameter)
    adj_min=min(sign*(v-d)/2 for v in previous)
    require(adj_min>b+root[1],'圆角在部分极限组合下会超出轴肩')
    results=[]
    for ref in axial:
        before,station,far=[_position(ref,float(x*direction),direction,f)
                            for x,f in zip((first,lo,hi),faces)]
        if not (before[1]<=start<=station[0] and station[1]+root[1]<=stop<=far[0]):
            results.append(dict(anchor_mm=ref['anchor_mm'],anchor_face=ref['anchor_face'],status='transition_changes'))
            continue
        minimum=a+m*(station[0]-start)+root[0]*kmin
        maximum=b+m*(station[1]-start)+root[1]*kmax
        require(minimum<=maximum and maximum<adj_min,'相邻母线可能成为控制面')
        x=station[0]+root[0]*(1-m/low)
        results.append(dict(anchor_mm=ref['anchor_mm'],anchor_face=ref['anchor_face'],status='size_only',
                            shoulder_mm=pair(sorted(t*direction for t in station)),
                            radial_mm=pair((minimum,maximum)),
                            limiting_station_mm=round(float(direction*x),7)))
    return dict(limits=results,root_callout=callout['display'],radius_mm=pair(root),
                diameter_mm=pair(diameter),diameter_slope=fmt(m*2),
                finished_nominal=True,guaranteed=False)
