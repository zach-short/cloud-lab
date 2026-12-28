DAY = 24 * 60


def merge(windows):
    merged = []
    for start, end in sorted(windows):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def is_open(windows, minute):
    return any(start <= minute <= end for start, end in merge(windows))
