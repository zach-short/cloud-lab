# Report stock from the command line

New files: `stockroom/__main__.py` and `stockroom/report.py`.

`python3 -m stockroom report DATABASE [--format json|csv|text] [--below N] [--output FILE]`

- Default format is `text`: aligned columns SKU, NAME, QUANTITY, PRICE, with the price as `12.50`, then a line `TOTAL VALUE 1234.50` for quantity times price of the shown items.
- `json` prints `{"items": [...], "total_value_cents": N}` with the store's item fields. `csv` prints a header `sku,name,quantity,price` and CRLF line ends. A name that starts with `=`, `+`, `-` or `@` gets a leading apostrophe in CSV.
- `--below N` shows only items with a quantity below N.
- `--output FILE` writes the file with an atomic replace, so a failed run keeps the old file. Print nothing to standard output.
- Items are in SKU order. A missing database file is an error: exit code 2, one line on standard error, and do not create the file. A bad argument is also exit code 2.
- Text with non-ASCII names works when `PYTHONIOENCODING` is not set and the locale is `C`.
