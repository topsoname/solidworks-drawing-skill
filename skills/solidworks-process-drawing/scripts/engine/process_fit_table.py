"""Selected linear size verification for an explicitly named edition. No automatic fit selection."""
from fractions import Fraction
from re import fullmatch

from process_chain import fmt, pair


# GB/T 1800.2-2020 tables 3, 6–10 and 20–26. Upper inclusive size in mm.
# Widths and signed shaft deviations are in µm. IT4 serves only for
# the change of width at IT5. The previous upper end is excluded.
#   mm   IT4 IT5 IT6 IT7 IT8   f    g    k    m    n    p
_BANDS = (
    (3,    3,  4,  6, 10, 14,  -6,  -2,   0,   2,   4,   6),
    (6,    4,  5,  8, 12, 18, -10,  -4,   1,   4,   8,  12),
    (10,   4,  6,  9, 15, 22, -13,  -5,   1,   6,  10,  15),
    (18,   5,  8, 11, 18, 27, -16,  -6,   1,   7,  12,  18),
    (30,   6,  9, 13, 21, 33, -20,  -7,   2,   8,  15,  22),
    (50,   7, 11, 16, 25, 39, -25,  -9,   2,   9,  17,  26),
    (80,   8, 13, 19, 30, 46, -30, -10,   2,  11,  20,  32),
    (120, 10, 15, 22, 35, 54, -36, -12,   3,  13,  23,  37),
    (180, 12, 18, 25, 40, 63, -43, -14,   3,  15,  27,  43),
    (250, 14, 20, 29, 46, 72, -50, -15,   4,  17,  31,  50),
    (315, 16, 23, 32, 52, 81, -56, -17,   4,  20,  34,  56),
    (400, 18, 25, 36, 57, 89, -62, -18,   4,  21,  37,  62),
    (500, 20, 27, 40, 63, 97, -68, -20,   5,  23,  40,  68),
)
# Extra widths for key and slot checks, in micrometres. Same upper limits.
#             IT9, IT10, EI of D
_WIDTHS = {
    3:   (25, 40, 20),
    6:   (30, 48, 30),
    10:  (36, 58, 40),
    18:  (43, 70, 50),
    30:  (52, 84, 65),
    50:  (62, 100, 80),
    80:  (74, 120, 100),
    120: (87, 140, 120),
    180: (100, 160, 145),
    250: (115, 185, 170),
    315: (130, 210, 190),
    400: (140, 230, 210),
    500: (155, 250, 230),
}
_TABLE = {'D': 3, 'H': 6, 'JS': 7, 'K': 8, 'M': 9, 'N': 9, 'P': 10,
          'f': 20, 'g': 21, 'h': 22, 'js': 23, 'k': 24, 'm': 25, 'n': 25, 'p': 26}


def _deviations(row, letter, grade):
    stop, *values = row
    if grade == 10:  # D10 only (table 3).
        _, width, low = _WIDTHS[stop]
        return low, low+width
    width = _WIDTHS[stop][0] if grade == 9 else values[grade-4]
    if letter in ('JS', 'js'):
        high = Fraction(width, 2)
    elif letter in ('H', 'h', 'f', 'g'):
        high = {'H': width, 'h': 0, 'f': values[5], 'g': values[6]}[letter]
    else:
        offset = values[7+'kmnp'.index(letter.lower())]
        if letter.islower():
            # Table 24 sets ei to zero for k8. For m8 and n8, table 25
            # stops at 50 mm, even though M8 and N8 continue.
            if grade == 8 and letter in ('m', 'n') and stop > 50:
                return None
            high = width + (0 if grade == 8 and letter == 'k' else offset)
        elif letter == 'N' and grade == 9:
            high = -4 if stop == 3 else 0
        elif letter == 'M' and grade == 6 and stop == 315:
            # GB/T 1800.1-2020 table 2 note b specifies ES for (250, 315].
            high = -9
        else:
            # K, M and N through IT8, P through IT7, only above 3 mm.
            delta = width-values[grade-5] if stop > 3 and (letter != 'P' or grade <= 7) else 0
            high = delta-offset
    return high-width, high


def verify(source, code, nominal, lower, upper, supplied, *, size_name='直径'):
    """Compare both endpoints. The calling drawing determines the edition."""
    edition = fullmatch(r'GB\s*/\s*T\s*1800\.2\s*[-—–－]\s*(\d{4})(?:\s*表\s*(\d+))?', source)
    if not edition:
        return {}
    if edition[1] != '2020':
        return dict(check='other_edition')
    match = fullmatch(r'([a-zA-Z]+)([1-9][0-9]?)', code)
    if not match or not 0 < nominal <= 500:
        return dict(check='outside_verified_subset')
    letter, grade = match[1], int(match[2])
    if code not in ('h9', 'H9', 'JS9', 'N9', 'P9', 'D10') and (
            letter not in _TABLE or letter == 'D' or not 5 <= grade <= 8):
        return dict(check='outside_verified_subset')
    start = 0
    for row in _BANDS:
        if nominal <= row[0]:
            break
        start = row[0]
    stop = row[0]
    table = _TABLE[letter]
    if code == 'N9' and stop == 3:
        if nominal <= 1:
            return dict(edition='GB/T 1800.2-2020', table_number=table, check='conflict',
                        reason='表 9 脚注 a 规定 N9 仅适用于公称尺寸大于 1 mm')
        start = 1
    expected = _deviations(row, letter, grade)
    result = dict(edition='GB/T 1800.2-2020', table_number=table,
                  expected_over=fmt(start), expected_through=fmt(stop))
    if expected is None:
        return dict(result, check='conflict',
                    reason=f'表 {table} 在 {start} < 公称尺寸 ≤ {stop} mm 未列 {code}，需单独确认')
    limits = tuple(nominal+Fraction(x, 1000) for x in expected)
    result.update(expected_deviations_um=pair(expected), expected_limits_mm=pair(limits))
    conflict = []
    if limits[0] <= 0:
        conflict.append(f'按该公差带计算的{size_name}下限须为正')
    if edition[2] and edition[2] != str(table):
        conflict.append(f'表号应为 {table}')
    if lower is not None and (start, stop) != (lower, upper):
        conflict.append(f'应查 {start} < 公称尺寸 ≤ {stop} mm')
    if supplied is not None and supplied != expected:
        conflict.append(f'极限偏差应为 {pair(expected)} μm，给定 {pair(supplied)} μm')
    if conflict:
        return dict(result, check='conflict', reason=f'{code} 与指定版本不符，'+'，'.join(conflict))
    if supplied is None:
        return dict(result, check='reference_only')
    return dict(result, check='matched', table_values_verified=True)
