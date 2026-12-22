"""Local GUI entry point with CPU-only, non-GUI study commands."""
import argparse
from pathlib import Path
import sys


def main():
    if sys.argv[1:2] and sys.argv[1] in ("bessel-sweep", "bessel-validate", "bessel-replay"):
        from bessel_cli import main as bessel_main
        return bessel_main(sys.argv[1:])
    parser = argparse.ArgumentParser(description="Barker CW Doppler simulator")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--validate", action="store_true", help="run all numerical reference cases")
    group.add_argument("--benchmark", action="store_true", help="measure CPU timings and sweep")
    group.add_argument("--sweep", type=Path, help="write a default 101-row sweep to .csv or .npz")
    args = parser.parse_args()
    if args.validate:
        from validation import report
        ok, text = report()
        print(text)
        return 0 if ok else 1
    if args.benchmark:
        from validation import benchmark
        benchmark()
        return 0
    if args.sweep:
        from sweeps import sweep
        if args.sweep.suffix.lower() not in (".csv", ".npz"):
            parser.error("Sweep output must be .csv or .npz")
        sweep().save(args.sweep)
        return 0

    from app import application, Window
    app = application()
    window = Window()
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
