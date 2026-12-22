"""Interactive browser of the same Study objects produced by the CLI."""
import threading

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore as Q, QtWidgets as W

from bessel_cases import Plan, PRESETS, AXES, HOLDOUTS, RANDOM, axes, cases
from bessel_sweeps import METHODS, WINDOW_METHODS, VELOCITY, run
from edge_fit import NORMS
from plots import TEAL, BLUE, AMBER, PINK, COLORS, REFS, combo, plot, row, image_scale, set_image

VIEWS = ("Comparison", "Heatmap", "Waterfall", "Waterfall dB", "Fractional alignment",
         "Threshold search", "Ratio distribution", "Coverage tradeoff", "Scores", "Threshold optima",
         "Group scores", "Ratio statistics")
METRICS = {
    "Edge / reference":"ratio", "Estimate · mph":"speed_mph", "Signed error · mph":"error_mph",
    "Absolute error · mph":"abs_mph", "Relative error":"relative_error", "Confidence":"confidence",
    "Fit RMS":"rms", "Competing minima":"ambiguity", "Useful harmonics":"useful",
    "Edge lines":"lines", "Edge SNR · dB":"snr_db","Failure":"failure", "False valid":"false_valid",
    "Deviation from ⅓":"deviation", "Individual best ratio":"best_ratio", "Power beyond edge":"beyond",
    "Estimated β":"beta_fit","β error":"beta_error","Transition · Hz":"width_hz",
    "Transition · mph":"width_mph","Transition / speed":"width_fraction",
    "Fitted width · Hz":"fit_width_hz","Fitted width · mph":"fit_width_mph","Fitted / expected width":"fit_fraction",
    "Transition · bins":"width_bins","Transition · lines":"width_lines","Amplitude NRMSE":"amplitude_nrmse",
    "Capture · turns":"turns","Bin · Hz":"resolution","Main lobe · Hz":"lobe_hz",
    "Shaft · Hz":"fr_hz","Passage · Hz":"blade_pass_hz","Ablation Δ · mph":"delta_mph",
    "Normalization span · mph":"norm_sensitivity_mph","Threshold span · mph":"threshold_sensitivity_mph",
}
STATS = ("mae","bias_mph","median","rmse","maximum","p90","p95","p99","coverage","invalid",
         "false_valid","dangerous","correct_pass","correct_fail","false_pass","false_fail","indeterminate")
PALETTE = (TEAL,*COLORS,*REFS,"#e0d0ee")
DASH = Q.Qt.PenStyle.DashLine


class Runner(Q.QThread):
    updated = Q.Signal(int,int,float)
    done = Q.Signal(object)

    def __init__(self,inputs,plan,source):
        super().__init__()
        self.inputs,self.plan = inputs,plan
        self.source = source
        self.cancel = threading.Event()

    def run(self):
        try:
            self.done.emit(run(*self.inputs,self.plan,self.updated.emit,self.cancel.is_set,**self.source))
        except Exception as error:
            self.done.emit(str(error))


def _values(text):
    return tuple(float(v.strip()) for v in text.split(",") if v.strip())


class SweepView(W.QWidget):
    load = Q.Signal(object,object)

    def __init__(self, windowed=False):
        super().__init__()
        self.inputs = self.study = self.worker = None
        self.source = {}
        self.start = W.QPushButton("Run sweep")
        self.start.clicked.connect(self.launch)
        self.save = W.QPushButton("Export sweep")
        self.save.clicked.connect(self.export)
        self.save.setEnabled(False)
        self.preset = combo(["passages"] if windowed else PRESETS)
        self.methods = WINDOW_METHODS if windowed else METHODS
        self.progress = W.QProgressBar()
        self.progress.setRange(0,100)
        self.progress.setValue(0)
        self.progress.setMaximumWidth(155)
        self.quick = W.QCheckBox("Quick grid")
        self.fine = W.QCheckBox("Fine ratios")
        self.holdout = combo(HOLDOUTS)
        self.limit = W.QDoubleSpinBox()
        self.limit.setRange(.1,9999)
        self.limit.setValue(250.)
        self.limit.setSuffix(" mph")
        self.seed = W.QSpinBox()
        self.seed.setRange(0,99999999)
        self.seed.setValue(42)
        self.repeats = combo(["10 · Quick","100 · Standard","1000 · Extended"])
        self.x,self.y = combo(AXES),combo(AXES,"Diameter mm")
        self.xs,self.ys = W.QLineEdit(),W.QLineEdit()
        for widget in (self.xs,self.ys):
            widget.setPlaceholderText("Default or 1, 2, 3…")
            widget.setClearButtonEnabled(True)
        self.random = W.QPushButton("Randomize…")
        menu = W.QMenu(self.random)
        self.toggles = {}
        for name in RANDOM:
            action = menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(name in Plan().random)
            self.toggles[name] = action
            action.toggled.connect(self.budget)
        self.random.setMenu(menu)
        self.info = W.QLabel()
        self.info.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        self.info.setObjectName("subtle")
        self.params = W.QWidget()
        panel = W.QVBoxLayout(self.params)
        panel.setContentsMargins(0,0,0,0)
        self.grid = W.QWidget()
        grid = row(W.QLabel("X"),self.x,self.xs,W.QLabel("Y"),self.y,self.ys)
        grid.setContentsMargins(0,0,0,0)
        self.grid.setLayout(grid)
        self.noise = W.QWidget()
        noise = row(self.repeats,W.QLabel("Master seed"),self.seed,self.random,None)
        noise.setContentsMargins(0,0,0,0)
        self.noise.setLayout(noise)
        panel.addWidget(self.grid)
        panel.addWidget(self.noise)
        panel.addLayout(row(W.QLabel("Hold out"),self.holdout,self.quick,self.fine,None,self.limit))
        if windowed:
            self.params.hide()
            self.preset.setEnabled(False)
        self.view = combo(VIEWS)
        self.metric_box = combo(METRICS)
        self.method = combo(self.methods,"Bessel")
        self.norm = combo(NORMS,"Median")
        self.stat = combo(STATS)
        self.compare = W.QCheckBox("Compare")
        self.compare.setChecked(not windowed)
        self.chart = plot("One-third rule","","")
        self.chart.addLegend(brush="#0c1725dc",colCount=3)
        self.image = plot("Grid","","")
        self.img,self.scale = image_scale(self.image,"")
        self.table = W.QTableWidget()
        self.table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.pages = W.QStackedWidget()
        for widget in (self.chart,self.image,self.table):
            self.pages.addWidget(widget)
        for chart in (self.chart,self.image):
            chart.scene().sigMouseClicked.connect(self.clicked)
        self.image.scene().sigMouseMoved.connect(self.hover)
        self.traces = []
        self.message = W.QLabel("Uses the current scene and frame zero. Reference and ablation select controlled scenes.")
        if windowed:
            self.message.setText("Run a fit on each complete Window FFTs ×2 spectrum. Click a point to inspect it.")
            self.metric_box.setCurrentText("Estimate · mph")
        self.message.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        self.message.setObjectName("subtle")
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(2,3,2,0)
        if windowed:
            self.preset.setParent(self)
            self.preset.hide()
            layout.addLayout(row(self.start,self.progress,None,self.save))
        else:
            layout.addLayout(row(self.preset,self.start,self.progress,None,self.save))
        layout.addWidget(self.params)
        layout.addWidget(self.info)
        layout.addLayout(row(self.view,self.metric_box,self.stat,self.method,self.norm,None,self.compare))
        layout.addWidget(self.pages,1)
        layout.addWidget(self.message)
        for widget in (self.view,self.method,self.norm,self.metric_box,self.stat):
            widget.currentIndexChanged.connect(self.draw)
        self.compare.toggled.connect(self.draw)
        for widget in (self.preset,self.holdout,self.x,self.y,self.repeats):
            widget.currentIndexChanged.connect(self.budget)
        for widget in (self.xs,self.ys):
            widget.textChanged.connect(self.budget)
        self.quick.toggled.connect(self.budget)
        self.draw()
        self.budget()

    def set_inputs(self,config,options,**source):
        self.inputs = config,options
        self.source = source
        self.budget()

    def plan(self):
        name = self.preset.currentText()
        xy = name=="grid"
        return Plan(name,self.x.currentText(),self.y.currentText(),
                    _values(self.xs.text()) if xy else (),_values(self.ys.text()) if xy else (),
                    self.seed.value(),10**(1+self.repeats.currentIndex()),
                    tuple(key for key,t in self.toggles.items() if t.isChecked()),self.limit.value(),
                    self.holdout.currentText(),self.fine.isChecked(),self.quick.isChecked())

    def budget(self):
        name = self.preset.currentText()
        self.grid.setVisible(name=="grid")
        self.noise.setVisible(name=="noise")
        if self.worker or not self.inputs:
            return
        try:
            p = self.plan()
            if name=="passages":
                count = len(self.source["capture"].starts)
            elif name=="noise":
                count = p.repeats*10
            elif name=="alignment":
                count = (41 if p.quick else 801)*4
            else:
                count = sum(1 for _ in cases(*self.inputs,p))
            message = f"{count:,} cases  ·  rough budget {count*.15:.1f} s at 0.15 s/case  ·  mesh and CPU dependent"
        except ValueError as e:
            message = str(e)
        self.info.setText(message)

    def launch(self):
        if self.worker:
            self.worker.cancel.set()
            self.start.setText("Stopping…")
            return
        if not self.inputs:
            return
        try:
            p = self.plan()
            axes(p)
        except ValueError as error:
            self.message.setText(str(error))
            return
        self.start.setText("Cancel")
        self.save.setEnabled(False)
        self.params.setEnabled(False)
        self.preset.setEnabled(False)
        self.worker = Runner(self.inputs,p,self.source)
        self.worker.updated.connect(self.update_progress)
        self.worker.done.connect(self.finish)
        self.worker.start()

    def update_progress(self,i,n,elapsed):
        self.progress.setMaximum(n)
        self.progress.setValue(i)
        self.info.setText(f"{i}/{n}  ·  {elapsed:.1f} s elapsed  ·  " +
                          (f"about {(n-i)*elapsed/i:.1f} s remaining" if i<n else "Summarizing…"))

    def shutdown(self):
        if self.worker:
            self.worker.cancel.set()
            self.worker.wait()

    def finish(self,study):
        self.worker.wait()
        self.worker = None
        self.start.setText("Run sweep")
        self.preset.setEnabled(self.preset.currentText()!="passages")
        self.params.setEnabled(True)
        if isinstance(study,str) or not study.records:
            self.message.setText(study if isinstance(study,str) else "No completed cases")
        else:
            self.study = study
            self.info.setText(f"{len(study.records)} cases in {study.elapsed:.1f} s   ·   "+
                              ("Partial results" if study.partial else "Click a case to inspect the exact scene"))
            self.view.setCurrentText("Heatmap" if axes(study.plan)[1] else "Comparison")
            self.draw()
        self.save.setEnabled(self.study is not None)

    def export(self):
        target = W.QFileDialog.getExistingDirectory(self,"Save all sweep data")
        if target:
            try:
                self.study.save(target)
                self.message.setText("Saved "+target)
            except OSError as exc:
                self.message.setText(str(exc))

    def _curve(self,x,y,label,index,dots=True):
        color = PALETTE[index%len(PALETTE)]
        self.chart.plot(np.asarray(x,dtype=float),np.asarray(y,dtype=float),
                        pen=pg.mkPen(color,width=1.5) if dots is not None else None,
                        symbol="o" if dots is not False else None,symbolSize=5,
                        symbolBrush=color,symbolPen=None,name=label,connect="finite")

    def _line(self,pos,vertical=False,color="#b4c5d4"):
        self.chart.addLine(**{"x" if vertical else "y":pos},pen=pg.mkPen(color,style=DASH))

    def draw(self):
        mode = self.view.currentText()
        self.metric_box.setVisible(mode in ("Comparison","Heatmap","Fractional alignment"))
        self.stat.setVisible(mode in ("Threshold search","Coverage tradeoff"))
        self.norm.setVisible(mode in ("Comparison","Heatmap","Ratio distribution","Threshold search"))
        self.compare.setVisible(mode not in ("Scores","Threshold optima","Heatmap","Waterfall","Waterfall dB",
                                             "Group scores","Ratio statistics"))
        s = self.study
        if not s:
            return
        self.chart.clear()
        for item in self.traces:
            self.image.removeItem(item)
        self.traces.clear()
        self.chart.getAxis("bottom").setTicks(None)
        self.mapping = None
        xname,yname = axes(s.plan)
        method,norm = self.method.currentText(),self.norm.currentText()
        key = METRICS[self.metric_box.currentText()]
        label = self.metric_box.currentText()
        if key=="ratio":
            key = "ratio_"+norm
        compare = self.compare.isChecked()
        methods = self.methods if compare else (method,)
        norms = NORMS if compare else (norm,)
        self.message.setText("Missing or rejected readings are gaps. A gray grid cell has no valid value.")
        tables = {"Scores":s.summary, "Threshold optima":s.optima, "Group scores":s.grouped,
                  "Ratio statistics":s.distribution}
        if mode in tables:
            data = tables[mode]
            self.pages.setCurrentWidget(self.table)
            if not data:
                self.table.clear()
                self.table.setRowCount(0)
                self.message.setText("No data for this view. Group scores require a two-axis study.")
                return
            self.table.setRowCount(len(data))
            self.table.setColumnCount(len(data[0]))
            self.table.setHorizontalHeaderLabels(list(data[0]))
            for i,entry in enumerate(data):
                for j,v in enumerate(entry.values()):
                    self.table.setItem(i,j,W.QTableWidgetItem(f"{v:.5g}" if isinstance(v,float) else str(v)))
            self.table.resizeColumnsToContents()
            return
        if mode.startswith("Waterfall") or mode=="Heatmap":
            self.draw_image(s,key,method,mode)
            return
        self.pages.setCurrentWidget(self.chart)
        stat = self.stat.currentText()
        xlab,ylab = xname,label
        if mode=="Threshold search":
            for i,name in enumerate(norms):
                rows = [r for r in s.thresholds if r["norm"]==name]
                if rows:
                    self._curve([r["ratio"] for r in rows],[r[stat] for r in rows],name,i,False)
                for row_ in s.optima:
                    if row_["group"]=="All" and row_["norm"]==name:
                        self._line(row_["ratio"],True,PALETTE[i])
                    if (not compare and row_["group"] in ("Family","Carrier GHz")
                            and row_["norm"]==name and row_["set"]=="Exploratory"):
                        self._curve([row_["ratio"]],[row_[stat]],row_["group"]+" "+row_["label"],
                                    len(self.chart.listDataItems()),None)
            self._line(1/3,True)
            self.message.setText("Dashed lines mark ⅓ and exploratory minima. Turn off Compare for family and carrier optima.")
            xlab,ylab = "Linear threshold / reference",stat
        elif mode=="Ratio distribution":
            for i,name in enumerate(norms):
                v = np.array([r.info.get("ratio_"+name,np.nan) for r in s.records])
                if np.isfinite(v).any():
                    n,b = np.histogram(v[np.isfinite(v)],bins=24)
                    self._curve((b[1:]+b[:-1])/2,n,name,i)
            self._line(1/3,True)
            xlab,ylab = "True edge / reference","Count"
        elif mode=="Coverage tradeoff":
            for i,name in enumerate(methods):
                rows = [r for r in s.coverage if r["method"]==name]
                self._curve([r["coverage"] for r in rows],[r[stat] for r in rows],name,i)
            xlab,ylab = "Coverage",stat
        else:
            records = s.records
            values = [r.case.x for r in records]
            if mode=="Fractional alignment":
                values = [r.info.get("alignment",np.nan) for r in records]
                xlab = "Fractional part of β/N"
            elif isinstance(values[0],str):
                self.chart.getAxis("bottom").setTicks([list(enumerate(values))])
                values = list(range(len(values)))
            self.mapping = ("curve",np.asarray(values),records,[])
            for i,name in enumerate(norms if key.startswith("ratio_") else methods):
                metric = "ratio_"+name if key.startswith("ratio_") else key
                if metric in records[0].info and not key.startswith("ratio_") and i:
                    break
                ys = []
                for r in records:
                    f = r.readings.get(name,{})
                    valid = f.get("valid") or metric in ("failure","false_valid")
                    ys.append(r.info.get(metric,f.get(metric,np.nan) if valid else np.nan))
                if np.isfinite(ys).any():
                    self._curve(values,ys,name,i,None if yname or mode=="Fractional alignment" else True)
                    self.mapping[3].append(np.asarray(ys))
            if key.startswith("ratio_"):
                self._line(1/3)
            if key=="speed_mph":
                self._curve(values,[r.info.get("truth_mph",np.nan) for r in records],"True",12,False)
            if key=="beta_fit":
                self._curve(values,[r.info.get("beta",np.nan) for r in records],"True",12,False)
            if key=="error_mph":
                for y in (-10,-5,-3,-1,0,1,3,5,10):
                    self._line(y,color=TEAL if not y else "#526679")
        self.chart.setTitle(f"{s.plan.preset}   /   {mode}",color="#ddeaf8")
        self.chart.setLabel("bottom",xlab)
        self.chart.setLabel("left",ylab)
        self.chart.enableAutoRange()

    def draw_image(self,s,key,method,mode):
        self.pages.setCurrentWidget(self.image)
        xname,yname = axes(s.plan)
        self.image.setBackground("#46505e")
        self.image.showGrid(x=False,y=False)
        for side in ("left","bottom"):
            self.image.getAxis(side).setTicks(None)
        if mode=="Heatmap":
            xs,ys,m = s.matrix(key,method)
            self.mapping = ("matrix",xs,ys)
            for side,axis in (("left",ys),("bottom",xs)):
                step = max(1,len(axis)//10)
                self.image.getAxis(side).setTicks([[(i,str(v)) for i,v in enumerate(axis) if not i%step]])
            labels = (xname,yname or "Case")
            x,y = np.arange(len(xs)),np.arange(len(ys))
        else:
            m = np.stack([r.waterfall for r in s.records])
            if mode.endswith("dB"):
                m = 20*np.log10(np.maximum(m,1e-12))
            x,y = VELOCITY,np.arange(len(s.records))
            self.mapping = ("row",s.records)
            labels = ("Equivalent speed · mph","Case" if yname else xname)
            if not yname:
                self.image.getAxis("left").setTicks([list(enumerate(str(r.case.x) for r in s.records))[
                    ::max(1,len(y)//12)]])
            for color,k in (("white","truth_mph"),(PINK,"speed_mph")):
                vals = [r.info.get(k,np.nan) if k=="truth_mph" else
                        (r.readings[method][k] if r.readings and r.readings[method]["valid"] else np.nan)
                        for r in s.records]
                self.traces.append(self.image.plot(vals,y,pen=pg.mkPen(color,width=2),connect="finite"))
            self.message.setText("White indicates physical speed. Pink indicates the selected estimator. Click a row to inspect it.")
        finite = m[np.isfinite(m)]
        lo,hi = (finite.min(),finite.max()) if finite.size else (0.,1.)
        diverge = mode=="Heatmap" and key in ("deviation","error_mph","relative_error","beta_error","delta_mph","ratio_"+self.norm.currentText())
        if diverge:
            center = 1/3 if key.startswith("ratio_") else 0.
            radius = max(1e-6,hi-center,center-lo)
            lo,hi = center-radius,center+radius
        colors = ["#328bfa","#111c2b","#ff744e"] if diverge else ["#091220","#21618c","#38d3b6","#ffe188"]
        self.scale.setColorMap(pg.ColorMap(np.linspace(0,1,len(colors)),colors))
        if lo==hi:
            hi += 1.
        set_image(self.img,self.scale,m,x if len(x)>1 else [x[0],x[0]+1],y,(lo,hi))
        if len(x)==1:
            self.img.setRect(Q.QRectF(-.5,-.5,1,len(y)))
        self.image.setLabel("bottom",labels[0])
        self.image.setLabel("left",labels[1])
        title = self.metric_box.currentText() if mode=="Heatmap" else mode
        self.image.setTitle(f"{s.plan.preset}   /   {method}   /   {title}",color="#ddeaf8")
        self.image.enableAutoRange()

    def hover(self,pos):
        if not self.study or not self.mapping or self.pages.currentWidget() is not self.image:
            return
        record = self.at_position(pos)
        if not record:
            return
        name = self.method.currentText()
        if not record.readings:
            self.message.setText(record.info["reason"])
            return
        fit = record.readings[name]
        value = f"{fit['speed_mph']:.2f} mph" if fit["valid"] else fit["status"]
        name_x,name_y = axes(self.study.plan)
        xy = f"{name_x} {record.case.x}" + (f"  ·  {name_y} {record.case.y}" if name_y else "")
        note = record.info["band_status"]
        if note=="IN_BAND":
            note = record.case.label
        self.message.setText(f"{xy}  ·  {name} {value}  ·  {note}  {fit.get('reason','')}")

    def at_position(self,pos):
        chart = self.pages.currentWidget()
        if chart is self.table or not chart.getViewBox().sceneBoundingRect().contains(pos):
            return
        pt = chart.getViewBox().mapSceneToView(pos)
        kind,*args = self.mapping
        if kind=="matrix":
            xs,ys = args
            i,j = round(pt.x()),round(pt.y())
            if not (0<=i<len(xs) and 0<=j<len(ys)):
                return
            record = next((r for r in self.study.records if r.case.x==xs[i] and r.case.y==ys[j]),None)
        elif kind=="row":
            j = round(pt.y())
            record = args[0][j] if 0<=j<len(args[0]) else None
        else:
            x,records,curves = args
            dx,dy = chart.getViewBox().viewPixelSize()
            distance = np.full(len(x),np.inf)
            for y in curves:
                distance = np.fmin(distance,np.hypot((x-pt.x())/dx,(y-pt.y())/dy))
            if distance.min()>14:
                return
            record = records[distance.argmin()]
        return record

    def clicked(self,event):
        if not self.study or not self.mapping or event.button()!=Q.Qt.LeftButton:
            return
        record = self.at_position(event.scenePos())
        if record and record.readings:
            self.load.emit(record.case.config,record.case.options)
        elif record:
            self.message.setText(record.info["reason"])

