DAY = 24 * 60


def merge(windows):
    spans = []
    for start, end in windows:
        if not 0 <= start < DAY or not 0 <= end <= DAY:
            raise ValueError(f"window out of range: {(start, end)}")
        if end > start:
            spans.append((start, end))
        else:
            spans.append((start, DAY))
            if end:
                spans.append((0, end))
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def is_open(windows, minute):
    return any(start <= minute % DAY < end for start, end in merge(windows))
