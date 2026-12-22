"""Lazy experiment designs. Values on axes use the units in AXES."""
from dataclasses import dataclass, replace

import numpy as np

import bessel_math as bm
from bessel_analysis import Options, EXTRACTIONS
from config import Config, MPH, TAU
from dsp import WINDOWS
import simulation

AXES = {
    "Tooth %": tuple(range(101)),
    "Diameter mm": (25,50,75,100,125,150,175,200,250,300,400,500,600),
    "Width mm": (5,10,15,20,25,30,40,50),
    "Teeth": (1,2,3,4,5,6),
    "Carrier GHz": tuple(f/1e9 for f in bm.CARRIERS),
    "Roughness mm": (0,.01,.05,.1,.25,.5,1),
    "Diffuse RMS": (0,.01,.05,.1,.25,.5,1),
    "Elevation deg": (0,5,10,15,20,30,45,60),
    "Speed mph": (25,50,75,100,125,150,175,200,225,250,275,300,350,400),
    "Range m": (.25,.5,1,1.5,2,3,5),
    "Phase deg": tuple(range(0,361,5)),
    "FFT size": tuple(2**n for n in range(8,15)),
    "Window": WINDOWS,
    "Turns": (.5,1,2,3,4,5,8,10,20),
    "Extraction": EXTRACTIONS,
    "Profile": bm.KINDS,
    "Surface seed": tuple(range(10)),
}
RANDOM = ("Start angle","Mixer phase","Range","ADC noise","Gain","DC bias","Saturation",
          "Roughness","Reflectivity","Diffuse","Spur","Broadband","RPM","Acceleration","Elevation")
HOLDOUTS = ("Diameter mm","Family","Surface seed","Teeth","Carrier GHz")
SNR = (-10,-5,0,5,10,15,20,30,40,60)
PRESETS = ("geometry","grid","reference","disk","phase","range","alignment","frequency","windows",
           "turns","noise","safety","ablation","holdout","profiles","receiver")


@dataclass(frozen=True)
class Plan:
    preset: str = "geometry"
    x: str = "Tooth %"
    y: str = "Diameter mm"
    xs: tuple = ()
    ys: tuple = ()
    seed: int = 42
    repeats: int = 10
    random: tuple = ("Start angle","Mixer phase","ADC noise")
    limit: float = 250.
    holdout: str = "Diameter mm"
    fine: bool = False
    quick: bool = False


@dataclass(frozen=True)
class Case:
    config: Config
    options: Options
    x: object
    y: object = ""
    label: str = ""
    snr: float | None = None


def axes(plan):
    p = plan
    x,y = {
        "geometry":("Tooth %",""), "grid":(p.x,p.y), "reference":("Scene",""),
        "disk":("Control",""), "phase":("Phase deg",""), "range":("Δ range mm",""),
        "alignment":("β","N"), "frequency":("Carrier GHz","Receiver"),
        "windows":("FFT size","Window"), "turns":("Turns","Extraction"),
        "noise":("Input SNR dB","Trial"), "safety":("Speed mph",""),
        "ablation":("Stage",""), "holdout":("Tooth %",p.holdout),
        "profiles":("Profile",""), "receiver":("Receiver",""), "passages":("Window #","")
    }[p.preset]
    if x == y:
        raise ValueError("Choose two distinct axes")
    return x,y


def _axis(c,o,name,value):
    p = c.physical
    fields = {"Tooth %":("tooth",.01),"Diameter mm":("diameter",.001),"Width mm":("width",.001),
              "Teeth":("teeth",1),"Carrier GHz":("carrier",1e9),"Roughness mm":("roughness",.001),
              "Diffuse RMS":("diffuse",1.),"Elevation deg":("elevation",TAU/360),
              "Range m":("distance",1.),"Surface seed":("seed",1)}
    if name in fields:
        key, unit = fields[name]
        v = value*unit
        if key in ("seed","teeth"):
            v = int(v)
        c = replace(c,physical=replace(p,**{key:v}))
    elif name == "Speed mph":
        c = replace(c,speed=value*MPH,rpm=None)
    elif name == "Phase deg":
        c = replace(c,receiver=replace(c.receiver,phase=value*TAU/360))
    elif name == "Extraction":
        o = replace(o,extraction=value)
    elif name == "Profile":
        o = replace(o,profile=replace(o.profile,kind=value,points=()),source="Analytical")
    elif name == "Window":
        c = replace(c,dsp=replace(c.dsp,window=value))
    elif name in ("FFT size","Turns"):
        if name == "Turns" and _fr(c)<=0:
            raise ValueError("Choose a rotating target for the turns experiment")
        n = int(value) if name == "FFT size" else max(2,round(value*c.receiver.rate/_fr(c)))
        c = replace(c,dsp=replace(c.dsp,size=n),duration=n/c.receiver.rate)
    elif name == "Family":
        width,count = {"Narrow":(.01,2),"Wide":(.04,2),"Half":(.025,1),"Cross":(.025,4)}[value]
        c = replace(c,physical=replace(p,width=width,teeth=count))
    return c,o


def _fr(c):
    return c.rpm/60 if c.rpm is not None else c.speed/(np.pi*c.physical.diameter)


def _instrument(c):
    # Explicit ESP32 comparison capture, with the simulator's analog settings.
    r = replace(c.receiver,practical=True,iq=False,rate=30000.)
    return replace(c,receiver=r,dsp=replace(c.dsp,size=4096),duration=4096/r.rate)


def _randomized(c,plan,index,trial):
    # Seed every variable independently so toggling a disturbance leaves
    # the others unchanged. Separate surface and electronics seeds.
    def draw(name,low,high):
        rng = np.random.default_rng([plan.seed,index,trial,RANDOM.index(name)])
        return float(rng.uniform(low,high))
    p,r = c.physical,c.receiver
    enabled = set(plan.random)
    if "Start angle" in enabled:
        c = replace(c,initial=draw("Start angle",0,TAU))
    if "Mixer phase" in enabled:
        r = replace(r,phase=draw("Mixer phase",0,TAU))
    if "Range" in enabled:
        p = replace(p,distance=p.distance*draw("Range",.95,1.05))
    if "Gain" in enabled:
        r = replace(r,gain=r.gain*draw("Gain",.5,1.5))
    if "DC bias" in enabled:
        r = replace(r,bias=r.bias+r.full_scale*draw("DC bias",-.15,.15))
    if "Saturation" in enabled:
        r = replace(r,gain=r.gain*draw("Saturation",1,12))
    if "Roughness" in enabled:
        p = replace(p,roughness=p.roughness or .0001,seed=int(draw("Roughness",1,999999)))
    if "Reflectivity" in enabled:
        p = replace(p,reflectivity=p.reflectivity*draw("Reflectivity",.5,1.5))
    if "Diffuse" in enabled:
        p = replace(p,diffuse=draw("Diffuse",0,.25))
    if "Spur" in enabled:
        r = replace(r,interference=.0005,interference_hz=draw("Spur",100,.45*r.rate))
    if "Broadband" in enabled:
        r = replace(r,noise=draw("Broadband",.00001,.0005))
    if "RPM" in enabled:
        scale = draw("RPM",.99,1.01)
        c = replace(c,speed=c.speed*scale,rpm=None if c.rpm is None else c.rpm*scale)
    if "Acceleration" in enabled:
        c = replace(c,acceleration=draw("Acceleration",-20,20))
    if "Elevation" in enabled:
        p = replace(p,elevation=p.elevation+draw("Elevation",-.035,.035))
    r = replace(r,seed=int(draw("ADC noise",1,999999)),practical=True)
    return replace(c,physical=p,receiver=r)


def cases(c=Config(),o=Options(),plan=Plan()):
    """Only controlled experiments override the indicated settings."""
    p = plan
    preset = p.preset
    xname,yname = axes(p)
    o = replace(o,frame=0)
    if preset in ("geometry","grid","phase","windows","turns","safety","holdout","profiles"):
        values = dict(AXES)
        if p.quick:
            values["Tooth %"] = (0,1,5,10,20,30,50,75,100)
            values["Phase deg"] = tuple(range(0,361,30))
        if preset == "safety":
            values[xname] = tuple(p.limit+i for i in (-15,-10,-5,-2,-1,0,1,2,5,10,15))
        if preset == "holdout":
            values["Family"] = ("Narrow","Wide","Half","Cross")
            if yname == "Surface seed":
                c = replace(c,physical=replace(c.physical,roughness=c.physical.roughness or .0001))
        if preset == "profiles":
            o = replace(o,oracle=True)
        if preset == "turns":
            # Use known spacing only to isolate amplitude extraction biases.
            o = replace(o,oracle=True,source="ADC")
        xs = p.xs or values[xname]
        ys = p.ys or (values[yname] if yname else ("",))
        for y in ys:
            for x in xs:
                cc,oo = _axis(c,o,yname,y)
                cc,oo = _axis(cc,oo,xname,x)
                yield Case(cc,oo,x,y)
    elif preset == "noise":
        for i,snr in enumerate(p.xs or SNR):
            for trial in range(p.repeats):
                cc = _randomized(c,p,i,trial)
                yield Case(cc,replace(o,source="ADC"),snr,trial,
                           snr=snr if "ADC noise" in p.random else None)
    elif preset == "range":
        for mm in p.xs or np.linspace(0,c.physical.wavelength*500,13 if p.quick else 73):
            yield Case(replace(c,physical=replace(c.physical,distance=c.physical.distance+mm*.001)),o,mm)
    elif preset == "alignment":
        for n in p.ys or (1,2,3,4):
            for beta in p.xs or np.linspace(20,60,41 if p.quick else 801):
                radius = beta*c.physical.wavelength/(2*TAU)
                # Physical drawing is a backdrop. The analytical source
                # changes radius at fixed tip speed by default.
                cc = replace(c,physical=replace(c.physical,diameter=2*radius,width=radius/3,teeth=int(n),
                             elevation=0.,roughness=0.,diffuse=0.,point_strength=0.))
                yield Case(cc,replace(o,source="Analytical",oracle=True,profile=bm.Profile(count=int(n))),beta,n)
    elif preset == "frequency":
        for ghz in p.xs or AXES["Carrier GHz"]:
            cc,_ = _axis(c,o,xname,ghz)
            # Use the same wavelength-based mesh in the two receiver modes.
            phys = replace(cc.physical,mesh=min(cc.physical.mesh,cc.physical.wavelength/10))
            cc = replace(cc,physical=phys,angular=max(c.angular,simulation.recommended_angles(phys.diameter/2,phys.wavelength)))
            base = _instrument(cc)
            # Keep the analog simulation rate high enough for the signal
            # BEFORE anti-alias filtering even on a fixed 30 kS/s ADC.
            ratio = max(1,int(np.ceil(ghz/10.525)))
            wide = replace(base,receiver=replace(base.receiver,rate=30000.*ratio,lowpass=14000.*ratio),
                           dsp=replace(base.dsp,size=4096*ratio))
            base = replace(base,receiver=replace(base.receiver,oversample=max(base.receiver.oversample,2*ratio)))
            for label, cfg, opts in (
                ("Fixed",base,replace(o,source="ADC")),("Wide",wide,replace(o,source="ADC")),
                ("Geometry",wide,replace(o,source="Complex field",oracle=True)),
                ("Uniform",wide,replace(o,source="Analytical",oracle=True,profile=bm.Profile(count=phys.teeth)))):
                yield Case(cfg,opts,ghz,label)
    elif preset == "disk":
        disk = replace(c.physical,tooth=0.,roughness=0.,point_strength=0.,diffuse=0.,edge=0.)
        for label,params in (("Smooth",{}),("Rough",dict(roughness=.0001)),
                             ("Marker",dict(point_x=disk.diameter/2,point_strength=.001)),
                             ("Diffuse",dict(diffuse=.1)),("1% tooth",dict(tooth=.01))):
            yield Case(replace(c,physical=replace(disk,**params)),o,label)
    elif preset == "reference":
        bar = Config(physical=replace(Config().physical,tooth=1.))
        for name,kind,count in (("Point","Point",1),("Two points","Point",2),
                                ("Blade","Uniform",1),("Two blades","Uniform",2)):
            yield Case(bar,replace(o,source="Analytical",oracle=True,profile=bm.Profile(kind,count)),name)
        for source in ("Complex field","Real mixer"):
            yield Case(bar,replace(o,source=source,oracle=True),source)
        yield Case(_instrument(bar),replace(o,source="ADC",oracle=False,symmetry=0),"HB100")
    elif preset == "receiver":
        r = replace(c.receiver,practical=True)
        for label,params in (("Ideal",dict(practical=False)),("No HP",dict(highpass=0.)),
                             ("No LP",dict(lowpass=0.)),("Analog",{}),("ADC",{}),
                             ("I/Q",dict(iq=True)),("8 bit",dict(bits=8)),("Noise",dict(noise=.0001)),
                             ("Clip stress",dict(gain=10*r.gain)),("No DC removal",{})):
            cc = replace(c,receiver=replace(r,**params),dsp=replace(c.dsp,remove_dc=label!="No DC removal"))
            yield Case(cc,replace(o,source="Analog IF" if label=="Analog" else "ADC"),label)
    elif preset == "ablation":
        bar = replace(c.physical,tooth=1.,roughness=0.,diffuse=0.,point_strength=0.,edge=0.,weighting="Front")
        cc = replace(c,physical=bar,receiver=replace(c.receiver,practical=False,iq=False,noise=0.))
        oo = replace(o,oracle=True,profile=bm.Profile(count=bar.teeth))
        for i,source in enumerate(("Analytical","Closed form","Sampled blade"),1):
            yield Case(cc,replace(oo,source=source),i,label=source)
        oo = replace(oo,source="Complex field")
        for i,weight in enumerate(("Uniform","Both sides","Front"),4):
            yield Case(replace(cc,physical=replace(bar,weighting=weight)),oo,i,label=weight)
        cc = replace(cc,physical=replace(bar,diffuse=c.physical.diffuse or .1))
        yield Case(cc,oo,7,label="Diffuse")
        cc = replace(cc,physical=replace(cc.physical,roughness=c.physical.roughness or .0001))
        yield Case(cc,oo,8,label="Rough")
        yield Case(cc,replace(oo,source="Real mixer"),9,label="Real")
        # Stage 10 samples one long, approximately coherent turn sequence.
        practical = replace(cc,receiver=replace(cc.receiver,practical=True))
        fr = _fr(practical)
        if fr <= 0:
            raise ValueError("Choose a rotating target for the ablation study")
        n = round(32*cc.receiver.rate/fr)
        yield Case(replace(practical,dsp=replace(cc.dsp,window="boxcar",size=n),duration=n/cc.receiver.rate),
                   replace(oo,source="Analog IF"),10,label="Filtered, 32 turns")
        yield Case(practical,replace(oo,source="Analog IF"),11,label="Window")
        yield Case(replace(practical,receiver=replace(practical.receiver,noise=c.receiver.noise or .00001)),
                   replace(oo,source="ADC"),12,label="Noise + ADC")
