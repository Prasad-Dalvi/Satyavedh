import re
from scipy import stats


def p_is_wrong(computed, sign, reported):
    if sign == "=":
        return abs(computed - reported) > 0.01
    return computed > reported  # for "p < .05" the real p must be smaller


def check_statistics(text):
    """Re-calculate p-values for t-tests and F-tests written like t(28) = 2.20, p = .036"""
    problems = []

    t_pattern = r"t\((\d+)\)\s*=\s*(-?\d*\.?\d+),\s*p\s*([=<])\s*(\d*\.\d+)"
    for m in re.finditer(t_pattern, text):
        df = int(m.group(1))
        value = float(m.group(2))
        reported = float(m.group(4))
        computed = 2 * stats.t.sf(abs(value), df)
        if p_is_wrong(computed, m.group(3), reported):
            problems.append({"reported": m.group(0), "computedP": round(float(computed), 4)})

    f_pattern = r"F\((\d+),\s*(\d+)\)\s*=\s*(\d*\.?\d+),\s*p\s*([=<])\s*(\d*\.\d+)"
    for m in re.finditer(f_pattern, text):
        df1 = int(m.group(1))
        df2 = int(m.group(2))
        value = float(m.group(3))
        reported = float(m.group(5))
        computed = stats.f.sf(value, df1, df2)
        if p_is_wrong(computed, m.group(4), reported):
            problems.append({"reported": m.group(0), "computedP": round(float(computed), 4)})

    return problems
