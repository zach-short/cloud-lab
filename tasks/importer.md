# Import items from CSV

New file: `stockroom/importer.py` with `import_csv(store, text)`.

- The header names the columns `sku`, `name`, `quantity` and `price` in any order and any letter case. Extra columns are ignored. A missing required column raises `ValueError` that names the column. A leading byte order mark is allowed.
- `price` is a decimal amount such as `12.5` or `12.50`. Store whole cents exactly. More than two decimal places, a negative price or text is an error for that row.
- Trim spaces around `sku` and `name`. An empty `sku` is an error for that row.
- If a SKU occurs more than once in the file, add the quantities. The last name and price win.
- The import is all or nothing. If any row has an error, change nothing and raise `ImportFailed`, a `ValueError` with an attribute `errors`: a list of `(line, message)` in file order. `line` is the line number in the file where the row starts. The header is line 1. A quoted field can contain a line break.
- Skip blank lines. Return the number of different SKUs stored.
