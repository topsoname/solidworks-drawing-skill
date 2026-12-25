"""Index of verified edition transitions for drawing review, never a grading rule.

Only official metadata and short topic labels. A changed number or edition
alone cannot establish a change to a clause. Do not edit project requirements.
"""
from collections import defaultdict
import re
from unicodedata import normalize

SNAPSHOT = '2026-12-22'
_BASE = 'https://std.samr.gov.cn/gb/search/gbDetailed?id='
# GB/T edition, implementation date, full predecessor(s), SAMR record, topic.
# Lacking a recorded predecessor is not evidence of a change to another GB.
_CATALOG = """
65-2016 2016-06-01 65-2000 71F772D8139FD3A7E05397BE0A0AB82A 开槽圆柱头螺钉
68-2016 2016-06-01 68-2000 71F772D813A0D3A7E05397BE0A0AB82A 开槽沉头螺钉
75-2018 2019-07-01 75-1985 7E2903B0D64F5A63E05397BE0A0AF660 开槽长圆柱端紧定螺钉
75-2026 2027-03-01 . 61B74BF6F39E3800E06397BE0A0A8F4E 开槽圆柱端紧定螺钉
97.1-2002 2003-06-01 97.1-1985 71F772D79124D3A7E05397BE0A0AB82A 标准系列平垫圈
131-2006 2007-02-01 131-1993 71F772D7C281D3A7E05397BE0A0AB82A 表面结构表示
157-2025 2025-09-01 157-2001 36DE96AA3F69CD71E06397BE0A0A23D9 圆锥的锥度和锥角系列
192-2025 2025-12-01 192-2003 36DE96AA3F72CD71E06397BE0A0A23D9 普通螺纹牙型
193-2003 2004-01-01 193-1981 71F772D79C26D3A7E05397BE0A0AB82A 普通螺纹直径和螺距
196-2025 2025-10-01 196-2003 31DA5F377C388F08E06397BE0A0A4CFB 普通螺纹基本尺寸
197-2018 2018-10-01 197-2003 71F772D826B6D3A7E05397BE0A0AB82A 普通螺纹公差
275-2015 2015-10-01 275-1993 f2dw0t2f1pk%3D&mode=p 滚动轴承配合
307.1-2017 2018-05-01 307.1-2005 71F772D82156D3A7E05397BE0A0AB82A 向心轴承公差
307.2-2005 2005-08-01 307.2-1995 71F772D76918D3A7E05397BE0A0AB82A 滚动轴承测量和检验
307.3-2017 2017-12-01 307.3-2005 71F772D81903D3A7E05397BE0A0AB82A 滚动轴承通用规则
321-2005 2005-12-01 321-1980 71F772D769B5D3A7E05397BE0A0AB82A 优先数系
324-2008 2009-01-01 324-1988 71F772D77B8DD3A7E05397BE0A0AB82A 焊缝符号
868-1986 1987-06-01 GB868-1976 71F772D79B5ED3A7E05397BE0A0AB82A 平锥头铆钉
1031-2009 2009-11-01 1031-1995 71F772D7CBA5D3A7E05397BE0A0AB82A 表面粗糙度参数及数值
1095-2003 2004-02-01 1095-1979 71F772D79A24D3A7E05397BE0A0AB82A 平键键槽剖面
1097-2003 2003-12-01 1097-1979 71F772D79CFCD3A7E05397BE0A0AB82A 导向型平键
1098-2003 2004-02-01 1098-1979 71F772D79154D3A7E05397BE0A0AB82A 半圆键槽剖面
1099.1-2003 2003-12-01 . 71F772D8131FD3A7E05397BE0A0AB82A 普通型半圆键
1144-2001 2002-06-01 1144-1987 71F772D795F7D3A7E05397BE0A0AB82A 矩形花键
1182-2018 2019-04-01 1182-2008 7643B2F25130267CE05397BE0A0AAF6A 几何公差标注
1184-1996 1997-07-01 GB1184-1980 71F772D79A9FD3A7E05397BE0A0AB82A 未注形位公差
1800.1-2020 2020-11-01 1800.1-2009,1801-2009 A47A713B760F14ABE05397BE0A0ABB25 公差、偏差和配合基础
1800.2-2020 2020-11-01 1800.2-2009 A47A713B760C14ABE05397BE0A0ABB25 孔轴极限偏差
1804-2000 2000-12-01 11335-1989,1804-1992 71F772D783B2D3A7E05397BE0A0AB82A 线性和角度尺寸未注公差
1957-2006 2006-08-01 1957-1980 71F772D7680FD3A7E05397BE0A0AB82A 光滑极限量规
1958-2017 2018-05-01 1958-2004 71F772D8223FD3A7E05397BE0A0AB82A 几何公差检测与验证
3177-2009 2009-11-01 3177-1997 33De6OEo5S0%3D&mode=p 光滑工件尺寸检验
3505-2009 2009-11-01 3505-2000 71F772D7CC95D3A7E05397BE0A0AB82A 表面结构术语与参数
4249-2018 2019-04-01 4249-2009 7643B2F25128267CE05397BE0A0AAF6A 产品几何规范基本原则
4457.4-2002 2003-04-01 4457.4-1984 71F772D808DCD3A7E05397BE0A0AB82A 机械制图图线
4457.5-2013 2014-10-01 4457.5-1984 71F772D7EB2BD3A7E05397BE0A0AB82A 机械制图剖面区域
4458.1-2002 2003-04-01 4458.1-1984 71F772D79F7BD3A7E05397BE0A0AB82A 视图
4458.2-2003 2003-12-01 4458.2-1984 71F772D7A184D3A7E05397BE0A0AB82A 装配图序号
4458.3-2013 2014-10-01 4458.3-1984 71F772D800A5D3A7E05397BE0A0AB82A 轴测图
4458.4-2003 2003-12-01 4458.4-1984 71F772D7A185D3A7E05397BE0A0AB82A 尺寸注法
4458.5-2003 2003-12-01 4458.5-1984 71F772D7A186D3A7E05397BE0A0AB82A 尺寸公差与配合注法
4458.6-2002 2003-04-01 4458.1-1984 71F772D79582D3A7E05397BE0A0AB82A 剖视和断面
4459.1-1995 1996-07-01 4459.1-1984 71F772D76290D3A7E05397BE0A0AB82A 螺纹及紧固件表示
4459.2-2003 2003-12-01 4459.2-1984 71F772D7A07ED3A7E05397BE0A0AB82A 齿轮表示
4459.3-2000 2000-12-01 4459.3-1984 N53gCbm7dcE%3D&mode=p 花键表示
4459.4-2003 2003-12-01 4459.4-1984 71F772D76906D3A7E05397BE0A0AB82A 弹簧表示
4459.5-1999 2000-03-01 4459.5-1984 71F772D7C399D3A7E05397BE0A0AB82A 中心孔表示
4459.7-2017 2018-02-01 4459.7-1998 71F772D81B06D3A7E05397BE0A0AB82A 滚动轴承表示
4459.8-2009 2010-09-01 . 71F772D822DAD3A7E05397BE0A0AB82A 动密封圈通用简化表示
4459.9-2009 2010-09-01 4459.6-1996 71F772D7D32DD3A7E05397BE0A0AB82A 动密封圈特征简化表示
4604.1-2012 2013-03-01 4604-2006 71F772D7E262D3A7E05397BE0A0AB82A 向心轴承径向游隙
5277-1985 1986-06-01 . 71F772D7ACD2D3A7E05397BE0A0AB82A 螺栓和螺钉通孔
5782-2025 2026-02-01 5782-2016 42BA7D06A32DE936E06397BE0A0ACDC9 六角头螺栓
5796.1-2022 2022-10-01 5796.1-2005 DAB8B40046B6896BE05397BE0A0A0B32 梯形螺纹牙型
5796.2-2022 2022-10-01 5796.2-2005 DAB8B40046B5896BE05397BE0A0A0B32 梯形螺纹直径和螺距
5796.3-2022 2022-10-01 5796.3-2005 DAB8B40046B7896BE05397BE0A0A0B32 梯形螺纹基本尺寸
5796.4-2022 2022-10-01 5796.4-2005 DAB8B40046B4896BE05397BE0A0A0B32 梯形螺纹公差
6062-2009 2009-11-01 6062-2002 yBPQC3LyqLo%3D&mode=p 接触式表面结构测量仪器
6093-2001 2002-03-01 6093-1985 71F772D78423D3A7E05397BE0A0AB82A 量块
6170-2015 2016-04-01 6170-2000 ovm0uPn4HQA%3D&mode=p 1型六角螺母
6170-2026 2027-03-01 . sBRRHxt1GZE%3D&mode=p 1型六角螺母
10095.1-2022 2022-10-12 10095.1-2008 EB58F4DA904AB2A2E05397BE0A0A7D33 圆柱齿轮齿面偏差
10095.2-2023 2024-03-01 10095.2-2008 027A6096AF83643EE06397BE0A0A0867 圆柱齿轮径向综合偏差
10609.1-2008 2009-01-01 10609.1-1989 lgOCPlGYRAQ%3D&mode=p 标题栏
10609.2-2009 2010-09-01 10609.2-1989 71F772D7D331D3A7E05397BE0A0AB82A 明细栏
10610-2009 2009-11-01 10610-1998 71F772D7C5C4D3A7E05397BE0A0AB82A 表面结构评定
10920-2008 2009-05-01 8125-2004,6322-1986,10920-2003 71F772D75DF4D3A7E05397BE0A0AB82A 螺纹和光滑量规型式与尺寸
13361-2012 2012-12-01 13361-1992 71F772D7E170D3A7E05397BE0A0AB82A 制图通用术语
13576.1-2008 2009-02-01 13576.1-1992 71F772D77B86D3A7E05397BE0A0AB82A 锯齿形螺纹牙型
13576.2-2008 2009-02-01 13576.2-1992 71F772D77C06D3A7E05397BE0A0AB82A 锯齿形螺纹直径和螺距
13576.3-2008 2009-02-01 13576.3-1992 71F772D7F0F1D3A7E05397BE0A0AB82A 锯齿形螺纹基本尺寸
13576.4-2008 2009-02-01 13576.4-1992 n7HY9rbl63A%3D&mode=p 锯齿形螺纹公差
14689-2008 2009-01-01 14689-1993 71F772D7787CD3A7E05397BE0A0AB82A 图纸幅面及格式
14690-1993 1994-07-01 GB4457.2-1984 71F772D7889FD3A7E05397BE0A0AB82A 比例
14691-1993 1994-07-01 GB4457.3-1984 71F772D788A0D3A7E05397BE0A0AB82A 字体
14692-2008 2009-01-01 14692-1993 71F772D774EED3A7E05397BE0A0AB82A 投影法
15754-2025 2025-09-01 15754-1995 36DE96AA3F70CD71E06397BE0A0A23D9 圆锥的尺寸和公差标注
16671-2018 2019-04-01 16671-2009 7643B2F2512D267CE05397BE0A0AAF6A 最大最小实体及可逆要求
16675.1-2012 2012-12-01 16675.1-1996 71F772D7E333D3A7E05397BE0A0AB82A 图样画法简化表示
16675.2-2012 2012-12-01 16675.2-1996 71F772D802C7D3A7E05397BE0A0AB82A 尺寸简化注法
17450-1998 1999-07-01 . 71F772D78FA2D3A7E05397BE0A0AB82A 技术制图图线
17451-1998 1999-07-01 . 71F772D78FA3D3A7E05397BE0A0AB82A 技术制图视图
17452-1998 1999-07-01 . 71F772D78FA4D3A7E05397BE0A0AB82A 技术制图剖视和断面
17453-2005 2005-12-01 17453-1998 71F772D77C21D3A7E05397BE0A0AB82A 技术制图剖面区域
17851-2022 2023-04-01 17851-2010 F159DFC2A78A47EFE05397BE0A0AF334 基准和基准体系
17852-2018 2019-04-01 17852-1999 ZepZzSVznPY%3D&mode=p 轮廓度公差标注
24739-2009 2010-09-01 . 71F772D7D295D3A7E05397BE0A0AB82A 倾斜结构表示
38762.1-2020 2020-11-01 . JIwRVehtBLQ%3D&mode=p 线性尺寸公差
38762.2-2020 2020-11-01 . A47A713B765E14ABE05397BE0A0ABB25 其他尺寸公差
40742.1-2021 2022-05-01 . CE1E6A1DD3F258F6E05397BE0A0A68DF 几何精度检测与验证
40742.2-2021 2022-05-01 . CE1E6A1DD3DD58F6E05397BE0A0A68DF 几何特征检测与验证
40742.3-2021 2022-05-01 . CE1E6A1DD59958F6E05397BE0A0A68DF 功能量规和夹具
42124.3-2025 2025-12-01 6414-2017 36DE96AA3EC2CD71E06397BE0A0A23D9 铸件一般公差和加工余量
48124.1-2026 2027-01-01 . 5CB12E0EFAE52034E06397BE0A0A34FB 表面结构轮廓法的表示
48124.2-2026 2027-01-01 . 5CB12E0EFAE62034E06397BE0A0A34FB 表面结构轮廓法术语与参数
48124.3-2026 2027-01-01 . 5CB12E0EFAE72034E06397BE0A0A34FB 表面结构轮廓法规范操作集
"""


# Older bridges link multi-stage renumbering to the current record.
_BRIDGES = """
65-2000 2001-02-01 65-1985 71F772D75DA8D3A7E05397BE0A0AB82A 开槽圆柱头螺钉
68-2000 2001-02-01 68-1985 71F772D772A4D3A7E05397BE0A0AB82A 开槽沉头螺钉
1800.1-2009 2009-11-01 1800.2-1998,1800.3-1998,1800.1-1997 71F772D7CBFBD3A7E05397BE0A0AB82A 极限与配合基础
1800.2-2009 2009-11-01 1800.4-1999 71F772D7CBFDD3A7E05397BE0A0AB82A 极限偏差表
1801-2009 2009-11-01 1801-1999 71F772D7CC54D3A7E05397BE0A0AB82A 公差带和配合选择
10095.1-2008 2008-09-01 10095.1-2001 71F772D76DF1D3A7E05397BE0A0AB82A 圆柱齿轮偏差
10095.2-2008 2008-09-01 10095.2-2001 71F772D76DD3D3A7E05397BE0A0AB82A 齿轮径向综合偏差及跳动
1182-2008 2008-08-01 1182-1996 71F772D773B2D3A7E05397BE0A0AB82A 形状方向位置跳动公差
5782-2016 2016-06-01 5782-2000 5dLyf8uCEKs%3D&mode=p 六角头螺栓
6414-1999 2000-03-01 11350-1989,6414-1986 71F772D7BE07D3A7E05397BE0A0AB82A 铸件公差和加工余量
6414-2017 2017-12-29 6414-1999 71F772D829B3D3A7E05397BE0A0AB82A 铸件几何和尺寸公差
157-2001 2002-04-01 157-1989 71F772D794B7D3A7E05397BE0A0AB82A 锥度锥角系列
196-2003 2004-01-01 196-1981 71F772D79BB2D3A7E05397BE0A0AB82A 普通螺纹基本尺寸
192-2003 2004-01-01 192-1981 71F772D79C25D3A7E05397BE0A0AB82A 普通螺纹基本牙型
197-2003 2004-01-01 197-1981 71F772D79BD3D3A7E05397BE0A0AB82A 普通螺纹公差
131-1993 1994-07-01 GB131-1983 71F772D81868D3A7E05397BE0A0AB82A 表面粗糙度注法
"""


def _key(token):
    return 'GB '+token[2:] if token.startswith('GB') else 'GB/T '+token


_ENTRIES = {}
_HISTORY = {}
_REPLACED = defaultdict(list)
for _table, _line in [(_ENTRIES, s) for s in _CATALOG.strip().splitlines()] + [
        (_HISTORY, s) for s in _BRIDGES.strip().splitlines()]:
    _code, _day, _old, _link, _topic = _line.split()
    _id = _key(_code)
    _table[_id] = dict(edition=_id, effective=_day, topic=_topic, url=_BASE+_link)
    if _old != '.':
        for _v in _old.split(','):
            _REPLACED[_key(_v)].append(_id)

# The published replacement is not operative on the date of this snapshot.
# Only explicitly verified transitions belong here. A later publication on
# the same topic may have different scope (e.g. surface texture).
_FORTHCOMING = {'GB/T 75-2018':'GB/T 75-2026',
                'GB/T 6170-2015':'GB/T 6170-2026'}

# Avoid consuming fit grades, drawing scales, paragraph numbers and class suffixes.
_REF = re.compile(r'(?<![A-Z0-9_])GB\s*(?P<t>(?:/\s*)?T\s*)?'
                  r'(?P<num>[0-9]{1,6}(?:\.[0-9]{1,3})?)'
                  r'(?:\s*[-‐‑‒–—―−]{1,2}\s*(?P<year>[0-9]{2,4}))?'
                  r'(?![0-9A-Z_]|\.[0-9])')


def references(text):
    if not isinstance(text, str):
        raise ValueError('标准引用应为文本')
    for m in _REF.finditer(normalize('NFKC', text).upper()):
        code = ('GB/T ' if m['t'] else 'GB ') + m['num']
        yield code + ('-' + m['year'] if m['year'] else '')


def resolve(ref):
    """Describe a canonical reference as of the last checked snapshot only."""
    item = _ENTRIES.get(ref)
    prior = '-' not in ref
    if prior:
        keys = dict.fromkeys(k for k in (*_ENTRIES, *_REPLACED) if k.split('-')[0] == ref)
    else:
        keys = [ref]
    options, history = {}, {}
    pending = list(keys)
    seen = set()
    while pending:
        key = pending.pop(0)
        if key in seen:
            continue
        seen.add(key)
        if key in _ENTRIES:
            options[key] = None
        else:
            if key in _HISTORY:
                history[key] = dict(_HISTORY[key])
            pending.extend(_REPLACED.get(key, ()))
    if prior:
        status = 'undated'
    elif item:
        status = 'current_in_snapshot' if item['effective'] <= SNAPSHOT else 'pending'
    elif any(_ENTRIES[k]['effective'] <= SNAPSHOT for k in options):
        status = 'superseded'
    else:
        status = 'unknown'
    out = dict(reference=ref, snapshot=SNAPSHOT, status=status,
               records=[dict(_ENTRIES[k]) for k in options])
    if history:
        out['history'] = list(history.values())
    if not options:
        # Same number with a different year or a missing part number are
        # search leads only. Never silently guess an edition or a GB/T prefix.
        number = ref.split('-')[0]
        similar = [dict(row, relation='check_number') for k, row in _ENTRIES.items()
                   if k.split('-')[0] == number or k.startswith(number+'.')]
        if similar:
            out['related'] = similar
    for current, future in _FORTHCOMING.items():
        if current in options and future not in options:
            out.setdefault('related', []).append(dict(_ENTRIES[future], relation='scheduled'))
        if future in options and current not in options:
            out.setdefault('related', []).append(dict(_ENTRIES[current], relation='applicable_in_snapshot'))
    # SAMR lists both a full successor and a separate partial one for seals.
    if 'GB/T 4459.6-1996' in keys:
        out['related'] = [dict(_ENTRIES['GB/T 4459.8-2009'], relation='partial')]
    return out


def _fields(obj):
    # No arbitrary scanning of model names, paths, notes from other drawings or files.
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ('standard_checks', 'technical_requirements', 'requirements',
                     'standard', 'thread_standard', 'angle_standard', 'surface_standard',
                     'profile_standard', 'series_standard', 'fit_standard', 'marking_standard',
                     'fit', 'datum', 'position', 'roughness', 'geometry', 'machining_effect',
                     'scope_note', 'exceptions'):
                if isinstance(v, str):
                    yield v
                elif isinstance(v, (list, tuple)):
                    yield from (x for x in v if isinstance(x, str))
            if isinstance(v, (dict, list, tuple)):
                yield from _fields(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _fields(v)


def review(data):
    if 'standard_checks' in data:
        checks = data['standard_checks']
        if not isinstance(checks, list) or any(not isinstance(s, str) or
                not s.strip() for s in checks):
            raise ValueError('standard_checks 应为标准引用文本列表')
    rows = [resolve(k) for k in dict.fromkeys(ref for text in _fields(data)
                                              for ref in references(text))]
    for i, text in enumerate(data.get('standard_checks', []), 1):
        if not any(references(text)):
            # Keep unrecognized text local and avoid a silent pass.
            rows.append(dict(reference='#'+str(i), snapshot=SNAPSHOT,
                             status='unrecognized', records=[]))
    return rows


def alerts(rows):
    for row in rows:
        if row['status'] != 'current_in_snapshot':
            yield ['标准版本', row]
