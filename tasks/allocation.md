# Split an amount across lines

New file: `stockroom/allocation.py` with `allocate(total_cents, weights)`.

- Return a list of integers, one for each weight, in proportion to the weights. The sum is exactly `total_cents`.
- Use the largest remainder method: round each share toward zero, then give the remaining cents one at a time to the largest remainders. A tie goes to the earlier position.
- A weight of zero always gets zero. If all weights are zero, or the list is empty, return zeros when the total is zero and raise `ValueError` otherwise. A negative weight raises `ValueError`.
- A negative total is a refund. `allocate(-n, w)` is the negative of `allocate(n, w)` for each line.
- Weights are integers or `fractions.Fraction`. The result is exact for very large values. Raise `TypeError` for a float.
