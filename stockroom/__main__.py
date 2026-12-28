import sys

from stockroom import report, stocktake


def main(argv=None):
    parser = report.Parser(prog="stockroom", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    report.add_command(commands)
    stocktake.add_command(commands)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
