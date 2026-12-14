# Lumen start-up (linked by openpnp-lumen install.sh).  OpenPnP event "Startup" (main window shown).
# 1. Safe homing.  2. Scripting engines pooled only while a job runs (lib/lumen/enginepool.py).
# 3. Empty job at start -> offer to reopen the last job (board positions live in the job file).
# 4. Each machine enable -> OpenPnP's Photon bus search (feeder slot addresses; lib/lumen/feedersearch.py).
# 5. A camera left in another view than its machine view (OpenPnP closed meanwhile) gets the machine view back
#    (lib/lumen/camviews.py, Scripts > Lumen > 4 Machine setup > Camera views).
# Puts lib/lumen/homeguard.py in front of OpenPnP's Home (button, Machine > Home, hotkey): homed -> nozzles to
# safe Z (and the visual home checked free of the calibration target) before G28; not homed -> the person confirms
# nozzles up / target parked first.  machine.xml is not changed; remove the link to go back to plain Home.
try:
    import os as _os
    import sys as _sys
    from org.openpnp.model import Configuration as _C
    from org.openpnp.gui import MainFrame as _MF
    _lib = _os.path.join(str(_C.get().getConfigurationDirectory()), "lumen", "lib")
    if _lib not in _sys.path:
        _sys.path.insert(0, _lib)
    from lumen import homeguard as _hg
    _hg.install(_MF.get(), _C.get().getMachine())
except:                                   # bare: also Java exceptions/errors (Jython); OpenPnP must start anyway
    try:
        from org.pmw.tinylog import Logger as _L
        _L.warn("Lumen home-guard NOT installed: %s" % (_sys.exc_info()[1],))
    except:
        pass
try:
    from lumen import enginepool as _ep, oppnp as _op
    _ep_auto = _ep.start(_C.get().getMachine(), _C.get().getScripting(), _op.Settings(scripting),
                         lambda: _op.job_state(_MF.get()))
except:
    try:
        from org.pmw.tinylog import Logger as _L
        _L.warn("Lumen engine pool automatic mode NOT installed: %s" % (_sys.exc_info()[1],))
    except:
        pass
try:
    from lumen import feedersearch as _fs, oppnp as _op
    _fs.install(_C.get().getMachine(),
                lambda _s=scripting: bool(_op.Settings(_s).get(_fs.SETTING, True)))   # re-read: Feeders tick box
    if _C.get().getMachine().isEnabled():          # already enabled before this hook ran
        _fs._listener[0].machineEnabled(_C.get().getMachine())
except:
    try:
        from org.pmw.tinylog import Logger as _L
        _L.warn("Lumen feeder search on enable NOT installed: %s" % (_sys.exc_info()[1],))
    except:
        pass
try:
    from lumen import camviews as _cv, oppnp as _op
    from org.pmw.tinylog import Logger as _LG
    _m = _C.get().getMachine()
    _cams = list(_m.getCameras()) + [c for h in _m.getHeads() for c in h.getCameras()]
    _cv_store = _cv.Store(_op.lumen_dir(scripting))
    if _cv.pending(_cv_store, _cams):                # streams open a little after the start: retry in the background
        _op.in_background(lambda: _cv.restore_when_ready(_cv_store, _cams, lambda t: _LG.warn("Lumen camera views: " + t)))
except:
    try:
        from org.pmw.tinylog import Logger as _L
        _L.warn("Lumen camera views: startup check NOT run: %s" % (_sys.exc_info()[1],))
    except:
        pass
try:
    from lumen import lastjob as _lj
    _lj.offer_later(_MF.get())
except:
    try:
        from org.pmw.tinylog import Logger as _L
        _L.warn("Lumen last-job offer NOT run: %s" % (_sys.exc_info()[1],))
    except:
        pass
