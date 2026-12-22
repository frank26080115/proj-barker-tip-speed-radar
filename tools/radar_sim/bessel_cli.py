"""No Qt imports. Use run.bat bessel-sweep --help for experiment switches."""
import argparse
from dataclasses import replace
import json
import signal
from pathlib import Path
import sys

from config import Config
from bessel_cases import Plan, PRESETS, RANDOM, AXES, HOLDOUTS, cases, _instrument
from bessel_analysis import Options, SOURCES, restore, analyze, export_analysis
from bessel_sweeps import run
import simulation


def numbers(s):
    return tuple(float(v) for v in s.split(","))


def research_suite():
    """Reproduce the comparisons in docs/bessel-report.md."""
    default = Config()
    bar = replace(default,physical=replace(default.physical,tooth=1.))
    adc = _instrument(bar)
    for name in ("reference","disk","geometry","receiver","ablation","windows","turns","frequency",
                 "phase","range","noise","safety","profiles"):
        c = default if name=="geometry" else bar if name in ("turns","windows","frequency","ablation") else adc
        yield name,c,Options(),Plan(name)
    for source in ("Complex field","Real mixer"):
        yield source.replace(" ","_"),bar,Options(source,True),Plan()
    yield "geometry_adc",adc,Options(),Plan()
    yield "phase_iq",replace(adc,receiver=replace(adc.receiver,iq=True)),Options(),Plan("phase")
    # Independent controls to separate clipping from phase and noise.
    lower = replace(adc,receiver=replace(adc.receiver,gain=5.))
    for name in ("phase","noise","safety","receiver","geometry"):
        yield name+"_gain5",lower,Options(),Plan(name)
    yield "iq_gain5",replace(lower,receiver=replace(lower.receiver,iq=True)),Options(),Plan("phase")
    yield "phase_known_gain5",lower,Options(oracle=True),Plan("phase")
    yield "all_disturbances",lower,Options(),Plan("noise",random=RANDOM)
    yield "fractional",bar,Options(),Plan("turns",xs=(1.25,2.25,3.5,5.25,10.25))
    yield "calibration",lower,Options(),Plan("holdout",holdout="Family",quick=True,fine=True)
    yield "counts",adc,Options(),Plan("grid",y="Teeth",holdout="Teeth",quick=True)
    yield "diameters",adc,Options(),Plan("holdout",quick=True)
    yield "widths",adc,Options(),Plan("grid",y="Width mm",holdout="Family",quick=True)
    yield "seeds",adc,Options(),Plan("holdout",holdout="Surface seed",quick=True)
    yield "frequency_disk",replace(bar,physical=replace(bar.physical,tooth=.2)),Options(),Plan("frequency")
    yield "phase_safety",adc,Options(),Plan("grid",x="Speed mph",xs=(235,240,245,248,249,250,251,252,255,260,265),
                                          y="Phase deg",ys=tuple(range(0,180,15)))


def main(argv):
    parser = argparse.ArgumentParser(prog="run.bat "+argv[0])
    parser.add_argument("--preset",choices=PRESETS+("report",),default="geometry")
    parser.add_argument("--output",type=Path,default=Path("out/bessel"))
    parser.add_argument("--input",type=Path,help="config.json or study.json")
    parser.add_argument("--index",type=int,default=0,help="zero-based case ID in study.json")
    parser.add_argument("--source",choices=SOURCES)
    parser.add_argument("--oracle",action="store_true")
    parser.add_argument("--esp32",action="store_true",help="30 kS/s, 4096, real practical receiver")
    parser.add_argument("--quick",action="store_true")
    parser.add_argument("--fine",action="store_true",help="0.001 threshold increments")
    parser.add_argument("--x",choices=AXES,default="Tooth %")
    parser.add_argument("--y",choices=AXES,default="Diameter mm")
    parser.add_argument("--xs",type=numbers,default=())
    parser.add_argument("--ys",type=numbers,default=())
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--repeats",type=int,default=10)
    parser.add_argument("--random",nargs="*",choices=RANDOM,default=Plan().random)
    parser.add_argument("--limit",type=float,default=250.)
    parser.add_argument("--holdout",choices=HOLDOUTS,default=Plan().holdout)
    args = parser.parse_args(argv[1:])
    if argv[0]=="bessel-validate":
        import pytest
        return pytest.main(["-q","-p","no:cacheprovider","tests","-k","bessel or coherent or edge_fit or observation"])
    if args.repeats<1 or args.seed<0:
        parser.error("Expected positive repetitions and a nonnegative seed")
    c,o = Config(),Options()
    if args.input:
        raw = json.loads(args.input.read_text(encoding="utf-8"))
        c,o = restore(raw["cases"][args.index] if "cases" in raw else raw)
    if args.esp32:
        c = _instrument(c)
    o = replace(o,source=args.source or o.source,oracle=args.oracle or o.oracle)
    if argv[0]=="bessel-replay":
        export_analysis(analyze(simulation.simulate(c),o),args.output)
        print("Exported",args.output)
        return 0
    p = Plan(args.preset,args.x,args.y,args.xs,args.ys,args.seed,args.repeats,tuple(args.random),
             args.limit,args.holdout,args.fine,args.quick)
    jobs = research_suite() if args.preset=="report" else [("",c,o,p)]
    cancelled = False
    def interrupt(signum, frame):
        nonlocal cancelled
        cancelled = True
        print("Stopping after this case and saving partial results", flush=True)

    for name,c,o,p in jobs:
        count = sum(1 for _ in cases(c,o,p))
        print(name or p.preset,count,"cases, rough budget %.1f s (depends on mesh and CPU)" % (count*.15),flush=True)
        previous = signal.signal(signal.SIGINT, interrupt)
        try:
            study = run(c,o,p,stop=lambda:cancelled)
        finally:
            signal.signal(signal.SIGINT, previous)
        study.save(args.output/name)
        skipped = sum(not r.readings for r in study.records)
        print("Saved",args.output/name,"in %.2f s, %d infeasible cells" % (study.elapsed,skipped),flush=True)
        if cancelled:
            return 130
        if skipped==count:
            return 1
    return 0


if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
