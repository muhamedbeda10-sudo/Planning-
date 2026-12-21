"""An independent count of the model-space entities of an ASCII DXF file, by reading the raw group-code / value pairs.
It shares no code with the reader (no ezdxf), so agreement between the two is evidence and not an echo."""
from collections import Counter

_ATTACHED = {'VERTEX', 'SEQEND', 'ATTRIB'}        # belong to the POLYLINE or INSERT before them


def model_space_counts(path: str) -> dict[str, int]:
    with open(path, 'rb') as f:
        lines = f.read().decode('latin-1').replace('\r\n', '\n').split('\n')
    if lines and lines[0].startswith('AutoCAD Binary DXF'): raise ValueError('binary DXF')
    tags = [(lines[i].strip(), lines[i + 1].strip()) for i in range(0, len(lines) - 1, 2)]
    counts: Counter = Counter()
    in_entities = False
    current: list[tuple[str, str]] | None = None

    def close():
        if current is None: return
        kind = current[0][1]
        paper = any(c == '67' and v == '1' for c, v in current) or any(c == '410' and v.lower() != 'model' for c, v in current)
        if kind not in _ATTACHED and not paper: counts[kind] += 1

    for i, (code, value) in enumerate(tags):
        if code != '0':
            if current is not None: current.append((code, value))
            continue
        close(); current = None
        if value == 'SECTION':
            in_entities = i + 1 < len(tags) and tags[i + 1] == ('2', 'ENTITIES')
        elif value == 'ENDSEC':
            in_entities = False
        elif in_entities:
            current = [(code, value)]
    return dict(sorted(counts.items()))
