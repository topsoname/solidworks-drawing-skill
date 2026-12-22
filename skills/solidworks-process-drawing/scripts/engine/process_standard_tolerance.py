"""Standard tolerance widths in GB/T 1800.1-2020, table 1. No zone selection."""
from fractions import Fraction
from re import fullmatch

from process_chain import fields, fmt, identifier, require


# Printed units change after IT11. Columns indexed independently of process size.
_GRADES = ('IT01', 'IT0') + tuple('IT'+str(i) for i in range(1, 19))
# Upper inclusive, mm. IT01 ... IT11 in micrometres | IT12 ... IT18 in mm.
_ROWS = {
    3:    '.3 .5 .8 1.2 2 3 4 6 10 14 25 40 60 | .1 .14 .25 .4 .6 1 1.4',
    6:    '.4 .6 1 1.5 2.5 4 5 8 12 18 30 48 75 | .12 .18 .3 .48 .75 1.2 1.8',
    10:   '.4 .6 1 1.5 2.5 4 6 9 15 22 36 58 90 | .15 .22 .36 .58 .9 1.5 2.2',
    18:   '.5 .8 1.2 2 3 5 8 11 18 27 43 70 110 | .18 .27 .43 .7 1.1 1.8 2.7',
    30:   '.6 1 1.5 2.5 4 6 9 13 21 33 52 84 130 | .21 .33 .52 .84 1.3 2.1 3.3',
    50:   '.6 1 1.5 2.5 4 7 11 16 25 39 62 100 160 | .25 .39 .62 1 1.6 2.5 3.9',
    80:   '.8 1.2 2 3 5 8 13 19 30 46 74 120 190 | .3 .46 .74 1.2 1.9 3 4.6',
    120:  '1 1.5 2.5 4 6 10 15 22 35 54 87 140 220 | .35 .54 .87 1.4 2.2 3.5 5.4',
    180:  '1.2 2 3.5 5 8 12 18 25 40 63 100 160 250 | .4 .63 1 1.6 2.5 4 6.3',
    250:  '2 3 4.5 7 10 14 20 29 46 72 115 185 290 | .46 .72 1.15 1.85 2.9 4.6 7.2',
    315:  '2.5 4 6 8 12 16 23 32 52 81 130 210 320 | .52 .81 1.3 2.1 3.2 5.2 8.1',
    400:  '3 5 7 9 13 18 25 36 57 89 140 230 360 | .57 .89 1.4 2.3 3.6 5.7 8.9',
    500:  '4 6 8 10 15 20 27 40 63 97 155 250 400 | .63 .97 1.55 2.5 4 6.3 9.7',
    630:  '- - 9 11 16 22 32 44 70 110 175 280 440 | .7 1.1 1.75 2.8 4.4 7 11',
    800:  '- - 10 13 18 25 36 50 80 125 200 320 500 | .8 1.25 2 3.2 5 8 12.5',
    1000: '- - 11 15 21 28 40 56 90 140 230 360 560 | .9 1.4 2.3 3.6 5.6 9 14',
    1250: '- - 13 18 24 33 47 66 105 165 260 420 660 | 1.05 1.65 2.6 4.2 6.6 10.5 16.5',
    1600: '- - 15 21 29 39 55 78 125 195 310 500 780 | 1.25 1.95 3.1 5 7.8 12.5 19.5',
    2000: '- - 18 25 35 46 65 92 150 230 370 600 920 | 1.5 2.3 3.7 6 9.2 15 23',
    2500: '- - 22 30 41 55 78 110 175 280 440 700 1100 | 1.75 2.8 4.4 7 11 17.5 28',
    3150: '- - 26 36 50 68 96 135 210 330 540 860 1350 | 2.1 3.3 5.4 8.6 13.5 21 33',
}


def width_mm(size, grade):
    require(grade in _GRADES and 0 < size <= 3150, '标准公差等级或公称尺寸超出表 1 范围')
    start = 0
    for stop, row in _ROWS.items():
        if size <= stop:
            break
        start = stop
    um, mm = (part.split() for part in row.split('|'))
    index = _GRADES.index(grade)
    cell = (um+mm)[index]
    require(cell != '-', f'表 1 在该尺寸段未列出 {grade}')
    width = Fraction(cell)/(1000 if index < len(um) else 1)
    return width, start, stop


def placed_grade(spec, size):
    """The IT grade specifies width only. The caller must also identify the placement."""
    fields(spec, ('reference', 'code', 'placement'))
    source = identifier(spec['reference'])
    require(fullmatch(r'GB\s*/\s*T\s*1800\.1\s*[-—–－]\s*2020(?:\s*表\s*1)?', source),
            '仅核实了 GB/T 1800.1-2020 表 1 的标准公差宽度')
    code, place = identifier(spec['code']), identifier(spec['placement'])
    width, start, stop = width_mm(size, code)
    choices = {'lower_zero': 0, 'upper_zero': -width, 'symmetric': -width/2}
    require(place in choices, '工序公差须明确下偏差为零、上偏差为零或对称配置')
    low = choices[place]
    return (low, low+width), dict(reference=source, code=code, placement=place, width_mm=fmt(width),
                                 over_mm=fmt(start), through_mm=fmt(stop))
