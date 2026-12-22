"""Regression tests for the research harness and the estimator/truth boundary."""
from dataclasses import replace
import json

import numpy as np
import pytest
from shapely.geometry import Polygon

import bessel_analysis as ba
from bessel_cases import cases, Plan
from bessel_sweeps import run, statistics, Study, measure
from config import Config, Physical, MPH, C
import geometry
import simulation


@pytest.mark.parametrize("count",range(1,7))
@pytest.mark.parametrize("fraction",[.01,.35,1.])
def test_simple_star_mesh(count,fraction):
    p = Physical(tooth=fraction,teeth=count)
    m = geometry.build(p)
    polygon = Polygon(m.vertices)
    assert polygon.is_valid and polygon.exterior.is_ccw
    assert np.max(np.linalg.norm(m.vertices,axis=1)) == pytest.approx(.075,abs=1e-12)
    if count>=3:
        assert len(m.vertices)%count==0


def test_physical_reference_and_compensation():
    cfg = Config(physical=Physical(tooth=1.,elevation=np.pi/3))
    a = ba.analyze(simulation.simulate(cfg), ba.Options(angle_deg=60,source="Analytical",oracle=True))
    assert a.result.speed == pytest.approx(111.76)
    assert a.fr == pytest.approx(111.76/(np.pi*.15))
    assert a.projection == pytest.approx(.5)
    assert a.edge_hz == pytest.approx(111.76*10.525e9/C)
    assert a.speed_mph(a.edge_hz)==pytest.approx(250)
    assert ba.correct_speed(a.edge_hz,10.525e9,0)==pytest.approx(125)
    assert np.isnan(ba.correct_speed(a.edge_hz,10.525e9,90))
    assert a.speed_mph(a.fits["Bessel"].hz)==pytest.approx(250,abs=.001)
    assert (1/3)**2 == pytest.approx(1/9)


@pytest.mark.parametrize("oracle",[False,True])
def test_symmetric_disk(oracle):
    cfg = Config(physical=Physical(tooth=0.))
    r = simulation.simulate(cfg)
    for source in ("ADC","Complex field","Real mixer"):
        a = ba.analyze(r,ba.Options(source,oracle))
        assert a.observed.status=="UNOBSERVABLE_TARGET"
        assert all(f.status!="VALID" and np.isnan(f.hz) for f in a.fits.values())
        assert np.isnan(a.ratios["Median"])


def test_reference_results_and_comparison():
    work = list(cases(plan=Plan("reference")))
    assert len(work)==7
    example = work[3]
    a = ba.analyze(simulation.simulate(example.config),example.options)
    assert a.ratios["Theoretical"] == pytest.approx(.34550016,abs=1e-7)
    assert a.speed_mph(a.fits["Bessel"].hz) == pytest.approx(250,abs=.0001)
    raw = work[-1]
    assert raw.config.receiver.practical and not raw.options.oracle
    assert raw.config.dsp.size==4096 and raw.config.receiver.rate==30000


def test_invalid_geometry_is_a_gap():
    p = Plan("grid",xs=(0,100),ys=(25,150))
    s = run(Config(),ba.Options(),p)
    assert [r.info["status"] for r in s.records[:2]]==["INFEASIBLE"]*2
    xs,ys,m = s.matrix("error_mph","Crossing")
    assert xs==[0,100] and ys==[25,150]
    assert np.isnan(m[0]).all() and np.isnan(m[1,0]) and np.isfinite(m[1,1])
    assert s.summary[0]["attempted"]==2


def test_blind_values_ignore_simulation_truth():
    cfg = Config()
    r = simulation.simulate(cfg)
    altered = replace(r,omega=r.omega*1.43,config=replace(cfg,speed=23.,rpm=1500,
                     physical=replace(cfg.physical,diameter=.55,teeth=6)))
    # Same ADC record, deliberately contradictory evaluation metadata.
    expected,actual = map(ba.analyze,(r,altered))
    assert actual.fr!=expected.fr and actual.edge_hz!=expected.edge_hz
    assert actual.observed.spacing==expected.observed.spacing
    assert len(actual.alternatives)==6
    for k,fit in expected.fits.items():
        assert actual.fits[k].status==fit.status
        np.testing.assert_allclose(actual.fits[k].hz,fit.hz,rtol=1e-10)
    assert np.isnan(actual.references["Theoretical"])


def test_export_replay_and_seeds(tmp_path):
    plan = Plan("noise",xs=(40,),seed=817,repeats=2)
    cfg = Config()
    o = ba.Options()
    s = run(cfg,o,plan)
    s.save(tmp_path)
    data = json.loads((tmp_path/"study.json").read_text())
    assert not data["partial"]
    assert data["plan"]["seed"]==817
    assert len(data["cases"])==2
    assert len({r.case.config.receiver.seed for r in s.records})==2
    for i,case in enumerate(cases(cfg,o,plan)):
        c,o2 = ba.restore(data["cases"][i])
        assert c==s.records[i].case.config and o==o2
        r = measure(case,s.ratios)
        np.testing.assert_allclose(s.records[i].waterfall,r.waterfall,equal_nan=True)
        a = ba.analyze(simulation.simulate(c),o2)
        np.testing.assert_allclose(a.fits["Bessel"].hz,r.readings["Bessel"]["hz"])
        ba.export_analysis(a,tmp_path/"replay")
        assert ba.restore(json.loads((tmp_path/"replay/config.json").read_text()))==(c,o)
    assert (tmp_path/"grouped.csv").is_file()


def test_holdout_uses_only_calibration_groups():
    s = run(Config(),ba.Options(),Plan("grid",y="Teeth",xs=(25,50,75,100),ys=(1,2,3),holdout="Teeth"))
    held = next(r for r in s.optima if r["set"]=="Held out" and r["norm"]=="Median")
    for record in s.records:
        if str(record.info["Teeth"])==held["label"]:
            record.info["truth_mph"] *= .75
    other = Study(s.plan)
    other.records = s.records
    other.finish()
    revised = next(r for r in other.optima if r["set"]=="Held out" and r["norm"]=="Median"
                   and r["label"]==held["label"])
    assert revised["ratio"]==held["ratio"] and revised["mae"]!=held["mae"]


def test_limit_inclusive_and_abstention():
    values = statistics([249,250,251,252,253],[251,250,249,np.nan,256])
    assert values["coverage"]==.8 and values["false_pass"]==.2 and values["false_fail"]==.2
    assert values["correct_pass"]==.2 and values["correct_fail"]==.2 and values["indeterminate"]==.2
    assert values["above3"]==0.
    assert np.isnan(statistics([249],[np.nan])["mae"])


def test_partial_export(tmp_path):
    done = []
    s = run(Config(),ba.Options(),Plan(),lambda i,*args:done.append(i),lambda:len(done)>=2)
    s.save(tmp_path)
    assert s.partial and len(s.records)==2
    assert json.loads((tmp_path/"study.json").read_text())["partial"]
