# The plan's plate materials (plan.py): every library part is cut from one of MS HR, GI, Aluzinc, Aluminium or SS, read
# from its material and its name. One rule: the build (plan.py) reads it here.
import re


def plate(material, part):
    """the plan's material of a part, from its library material and its name"""
    t = f"{material} {part}".lower()
    if re.search(r'stainless|s\.s\b|\bss\b|non.?magnetic|sus ?304', t): return 'SS'
    if re.search(r'g\.i\b|galv|\bgi\b', t): return 'GI'
    if 'aluz' in t or 'iron sheet' in t: return 'Aluzinc'
    if re.search(r'\balu\b|alumin', t): return 'Aluminium'
    return 'MS HR'
