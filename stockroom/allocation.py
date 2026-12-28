from fractions import Fraction


def allocate(total_cents, weights):
    weights = list(weights)
    if not isinstance(total_cents, int):
        raise TypeError("total_cents must be an integer")
    if not all(isinstance(weight, (int, Fraction)) for weight in weights):
        raise TypeError("weights must be integers or fractions")
    if any(weight < 0 for weight in weights):
        raise ValueError("weights must not be negative")
    whole = sum(weights)
    if not whole:
        if total_cents:
            raise ValueError("cannot allocate a non-zero total without a positive weight")
        return [0] * len(weights)
    parts = [divmod(abs(total_cents) * weight, whole) for weight in weights]
    shares = [int(share) for share, _ in parts]
    by_remainder = sorted(range(len(parts)), key=lambda i: parts[i][1], reverse=True)
    for i in by_remainder[: abs(total_cents) - sum(shares)]:
        shares[i] += 1
    return [-share for share in shares] if total_cents < 0 else shares
