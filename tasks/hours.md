# Fix opening hours

File: `stockroom/hours.py`. A window is `(start, end)` in minutes after midnight. The end is exclusive.

- `merge(windows)` returns sorted windows with no overlap. Windows that touch become one window. A window inside another window must not shorten it.
- A window whose end is less than or equal to its start crosses midnight. `(1320, 120)` is open from 22:00 to 02:00. `merge` returns it as two windows, `(0, 120)` and `(1320, 1440)`. A window with equal start and end is open all day.
- `is_open(windows, minute)` accepts any integer minute and uses the minute of the day.
- Raise `ValueError` if a start is outside 0 to 1439 or an end is outside 0 to 1440.
- Do not change the input list.
