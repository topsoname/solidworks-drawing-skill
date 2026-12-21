"""Selected diameter verification for an explicitly named edition. No automatic fit selection."""
from re import fullmatch

from process_chain import fmt, pair


# GB/T 1800.2-2020 tables 6, 20, 21 and 22. Upper inclusive size in mm,
# IT5..IT8 widths and signed fundamental shaft deviations in micrometres.
# The lower end of each band is the preceding upper end (exclusive).
_BANDS = (
    (3,    4,  6, 10, 14,  -6,  -2),
    (6,    5,  8, 12, 18, -10,  -4),
    (10,   6,  9, 15, 22, -13,  -5),
    (18,   8, 11, 18, 27, -16,  -6),
    (30,   9, 13, 21, 33, -20,  -7),
    (50,  11, 16, 25, 39, -25,  -9),
    (80,  13, 19, 30, 46, -30, -10),
    (120, 15, 22, 35, 54, -36, -12),
    (180, 18, 25, 40, 63, -43, -14),
    (250, 20, 29, 46, 72, -50, -15),
    (315, 23, 32, 52, 81, -56, -17),
    (400, 25, 36, 57, 89, -62, -18),
    (500, 27, 40, 63, 97, -68, -20),
)


def verify(source, code, nominal, lower, upper, supplied):
    """Compare both endpoints. The calling drawing determines the edition."""
    edition = fullmatch(r'GB\s*/\s*T\s*1800\.2\s*[-—–－]\s*(\d{4})(?:\s*表\s*(\d+))?', source)
    if not edition:
        return {}
    if edition[1] != '2020':
        return dict(check='other_edition')
    if not fullmatch('[Hhfg][5-8]', code) or nominal > 500:
        return dict(check='outside_verified_subset')
    start = 0
    for row in _BANDS:
        if nominal <= row[0]:
            break
        start = row[0]
    stop, *values = row
    width = values[int(code[1])-5]
    letter = code[0]
    high = {'H': width, 'h': 0, 'f': values[4], 'g': values[5]}[letter]
    table = {'H': 6, 'h': 22, 'f': 20, 'g': 21}[letter]
    expected = (high-width, high)
    result = dict(edition='GB/T 1800.2-2020', table_number=table, expected_deviations_um=pair(expected),
                  expected_over=fmt(start), expected_through=fmt(stop))
    conflict = []
    if edition[2] and edition[2] != str(table):
        conflict.append(f'表号应为 {table}')
    if (start, stop) != (lower, upper):
        conflict.append(f'应查 {start} < 公称尺寸 ≤ {stop} mm')
    if supplied != expected:
        conflict.append(f'极限偏差应为 {pair(expected)} μm，给定 {pair(supplied)} μm')
    if conflict:
        return dict(result, check='conflict', reason=f'{code} 与指定版本不符，'+'，'.join(conflict))
    return dict(result, check='matched', table_values_verified=True)
