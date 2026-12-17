# -*- coding: utf-8 -*-
"""Zoom and pan for the Lumen windows' pictures (Jython, Swing), like OpenPnP's camera view.

Mouse wheel = zoom in / out at the mouse pointer, left drag = move the zoomed picture, right click = fit
again.  With min_scale < 1 the view also zooms OUT (below the fit) around anchor(), e.g. from a crop to the
whole camera frame drawn around it.  ZoomPan adds this to any JPanel that paints itself (the panel applies zp.apply(g) and maps clicks
with zp.to_view); ImageView is a ready panel for one image with an overlay painted in image pixels and
clicks reported in image pixels; image_window() opens it in a window with a text and buttons.
"""
from __future__ import absolute_import, division, print_function

from java.awt import BasicStroke, BorderLayout, Color, Dimension, FlowLayout, Font, Graphics2D, RenderingHints
from java.awt.event import MouseAdapter
from java.awt.geom import AffineTransform, Point2D
from java.awt.image import BufferedImage
from java.lang import System
from javax.swing import JButton, JEditorPane, JFrame, JPanel, JScrollPane, SwingUtilities, WindowConstants

HINT = u"wheel: zoom in / out \u00b7 drag: move \u00b7 right click: fit"


class _G(object):
    """Graphics2D calls through the public interface (Java 17 module access from Jython)."""

    def __init__(self, g):
        self._g = g._g if isinstance(g, _G) else g

    def __getattr__(self, name):
        m = getattr(Graphics2D, name)
        return lambda *a: m(self._g, *a)


class _Mouse(MouseAdapter):
    def __init__(self, zp):
        MouseAdapter.__init__(self)
        self.zp, self.last = zp, None

    def mouseWheelMoved(self, e):
        self.zp.wheel(e.getX(), e.getY(), e.getPreciseWheelRotation())

    def mousePressed(self, e):
        if getattr(self.zp.panel, "on_rect", None) is not None:   # ImageView rectangle mode: the drag draws
            self.last = None
            return
        self.last = (e.getX(), e.getY()) if SwingUtilities.isLeftMouseButton(e) else None

    def mouseDragged(self, e):
        if self.last is not None:
            self.zp.drag(e.getX() - self.last[0], e.getY() - self.last[1])
            self.last = (e.getX(), e.getY())

    def mouseReleased(self, e):
        self.last = None

    def mouseClicked(self, e):
        if SwingUtilities.isRightMouseButton(e):
            self.zp.reset()


class ZoomPan(object):
    """View transform of a panel: zoom min_scale ... 1x (fit) ... max_scale.  Zoomed in it is kept inside the
    panel; zoomed out (below 1x) it shrinks around anchor() (panel point, default the panel centre)."""

    def __init__(self, panel, max_scale=40.0, step=1.25, min_scale=1.0, anchor=None):
        self.panel, self.max_scale, self.step = panel, max_scale, step
        self.min_scale, self.anchor = min_scale, anchor
        self.at = AffineTransform()
        m = _Mouse(self)
        panel.addMouseListener(m)
        panel.addMouseMotionListener(m)
        panel.addMouseWheelListener(m)

    def scale(self):
        return self.at.getScaleX()

    def wheel(self, x, y, rotation):
        s = self.scale()
        new = min(self.max_scale, max(self.min_scale, s * self.step ** (-rotation)))
        if abs(new - 1.0) < 0.0001 or (self.min_scale >= 1.0 and new <= 1.0001):
            self.reset()
            return
        f = new / s
        t = AffineTransform()
        t.translate(x, y)
        t.scale(f, f)
        t.translate(-x, -y)
        self.at.preConcatenate(t)
        self._clamp()
        self.panel.repaint()

    def drag(self, dx, dy):
        if self.scale() <= 1.0001:                  # fit or zoomed out: the whole picture is visible
            return
        self.at.preConcatenate(AffineTransform.getTranslateInstance(dx, dy))
        self._clamp()
        self.panel.repaint()

    def _clamp(self):
        """Keep the zoomed panel area covering the panel (no empty border when dragging)."""
        s = self.scale()
        w, h = self.panel.getWidth(), self.panel.getHeight()
        if s < 1.0:
            ax, ay = self.anchor() if self.anchor is not None else (w / 2.0, h / 2.0)
            self.at.setTransform(s, 0, 0, s, ax * (1 - s), ay * (1 - s))
            return
        tx = min(0.0, max(w - w * s, self.at.getTranslateX()))
        ty = min(0.0, max(h - h * s, self.at.getTranslateY()))
        self.at.setTransform(s, 0, 0, s, tx, ty)

    def reset(self):
        self.at = AffineTransform()
        self.panel.repaint()

    def to_view(self, x, y):
        """Panel point (mouse) -> unzoomed panel point (where it would be at zoom 1x)."""
        p = self.at.inverseTransform(Point2D.Double(x, y), None)
        return p.getX(), p.getY()

    def apply(self, g):
        _G(g).transform(self.at)

    def text(self):
        return u"%s \u00b7 zoom %.1fx" % (HINT, self.scale())


class ImageView(JPanel):
    """One image, fitted; zoom / pan; overlay(g, k) paints in image pixels (k = screen pixels per image pixel);
    on_click(ix, iy) gets image pixels.  Rectangle mode (start_rect(on_rect)): a left drag draws a rectangle instead
    of moving the picture, on_rect(x0, y0, x1, y1) gets it in image pixels; the wheel still zooms."""

    def __init__(self, image, overlay=None, on_click=None, size=(900, 560)):
        JPanel.__init__(self)
        self.image, self.overlay, self.on_click = image, overlay, on_click
        self.on_rect, self.rect, self._rect_start = None, None, None
        self.setPreferredSize(Dimension(size[0], size[1]))
        self.setBackground(Color(40, 40, 40))
        self.zp = ZoomPan(self)
        self.shrunk = Shrunk()
        view = self

        class Click(MouseAdapter):
            def mouseClicked(self, e):
                if SwingUtilities.isLeftMouseButton(e) and view.on_click is not None and view.on_rect is None:
                    p = view.to_image(e.getX(), e.getY())
                    if p is not None:
                        view.on_click(p[0], p[1])

            def mousePressed(self, e):
                if view.on_rect is not None and SwingUtilities.isLeftMouseButton(e):
                    view._rect_start = view.to_image(e.getX(), e.getY())
                    view.rect = None

            def mouseDragged(self, e):
                if view.on_rect is not None and view._rect_start is not None:
                    p = view.to_image(e.getX(), e.getY())
                    if p is not None:
                        view.rect = (view._rect_start[0], view._rect_start[1], p[0], p[1])
                        view.repaint()

            def mouseReleased(self, e):
                if view.on_rect is not None and view._rect_start is not None and view.rect is not None:
                    r, fn = view.rect, view.on_rect
                    view._rect_start = None
                    if abs(r[2] - r[0]) > 3 and abs(r[3] - r[1]) > 3:
                        fn(min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3]))
        c = Click()
        self.addMouseListener(c)
        self.addMouseMotionListener(c)

    def fit(self):
        iw, ih = self.image.getWidth(), self.image.getHeight()
        w, h = self.getWidth(), self.getHeight() - 18
        s = min(w / float(iw), h / float(ih))
        return s, (w - iw * s) / 2.0, (h - ih * s) / 2.0

    def to_image(self, x, y):
        if self.image is None:
            return None
        vx, vy = self.zp.to_view(x, y)
        s, ox, oy = self.fit()
        ix, iy = (vx - ox) / s, (vy - oy) / s
        if 0 <= ix < self.image.getWidth() and 0 <= iy < self.image.getHeight():
            return ix, iy
        return None

    def set_image(self, image):
        self.image = image
        self.rect = None
        self.zp.reset()

    def zoom_centre(self, scale):
        """Zoom to scale (1 = fit) around the picture centre; applied at the next paint (the panel has a size then)."""
        self._pending_zoom = scale
        self.repaint()

    def _apply_zoom(self):
        s = getattr(self, "_pending_zoom", None)
        if not s or self.getWidth() <= 0:
            return
        self._pending_zoom = None
        s = max(1.0, min(self.zp.max_scale, s))
        cx, cy = self.getWidth() / 2.0, (self.getHeight() - 18) / 2.0
        self.zp.at.setTransform(s, 0, 0, s, cx * (1 - s), cy * (1 - s))
        self.zp._clamp()

    def start_rect(self, on_rect):
        """Rectangle mode on (on_rect(x0, y0, x1, y1) image px when a drag ends) or off (None)."""
        self.on_rect, self.rect, self._rect_start = on_rect, None, None
        self.repaint()

    def paintComponent(self, graphics):
        self.super__paintComponent(graphics)
        g = _G(graphics)
        quality(graphics)
        old = g.getTransform()
        self._apply_zoom()
        if self.image is not None:
            s, ox, oy = self.fit()
            g.setClip(0, 0, self.getWidth(), self.getHeight() - 18)
            self.zp.apply(graphics)
            g.translate(ox, oy)
            g.scale(s, s)
            draw_picture(graphics, self.image, self.shrunk, s * self.zp.scale())
            if self.overlay is not None:
                self.overlay(_G(graphics), s * self.zp.scale())   # wrapped: Java 17 blocks SunGraphics2D
            if self.rect is not None:
                x0, y0, x1, y1 = self.rect
                g.setColor(Color(255, 0, 255))
                g.setStroke(BasicStroke(float(2.0 / max(0.01, s * self.zp.scale()))))
                g.drawRect(int(min(x0, x1)), int(min(y0, y1)), int(abs(x1 - x0)), int(abs(y1 - y0)))
            g.setTransform(old)
            g.setClip(None)
        g.setColor(Color(220, 220, 220))
        g.setFont(Font(Font.SANS_SERIF, Font.PLAIN, 12))
        g.drawString(self.zp.text(), 6, self.getHeight() - 5)


def quality(graphics):
    """Smooth image scaling (bicubic) and antialiased marks: a camera picture drawn larger or smaller than
    its pixels stays as sharp as it can (the default, nearest neighbour, makes it blocky and jagged)."""
    g = _G(graphics)
    g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC)
    g.setRenderingHint(RenderingHints.KEY_RENDERING, RenderingHints.VALUE_RENDER_QUALITY)
    g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)


class Shrunk(object):
    """Smaller copies of a picture for drawing it at less than 1 screen pixel per picture pixel.  Java2D's
    bicubic / bilinear scaling only looks at the neighbouring pixels, so a 4x smaller drawing skips 3 of 4
    pixels (jagged, flickering, "worse than the camera view"); halving step by step averages all of them.
    get(img, k) -> (picture, factor): draw picture scaled by k / factor (between 0.5 and 1 when k < 1)."""

    def __init__(self):
        self.key, self.levels = None, []

    def get(self, img, k):
        if img is None or k >= 1.0:
            return img, 1.0
        key = System.identityHashCode(img)
        if key != self.key:
            self.key, self.levels = key, [img]
        n, f = 0, 1.0
        while k / f < 0.5 and self.levels[n].getWidth() > 8 and self.levels[n].getHeight() > 8:
            if n + 1 >= len(self.levels):
                self.levels.append(_half(self.levels[n]))
            n, f = n + 1, f / 2.0
        return self.levels[n], f


def _half(img):
    w, h = max(1, img.getWidth() // 2), max(1, img.getHeight() // 2)
    out = BufferedImage(w, h, BufferedImage.TYPE_INT_RGB)
    g = out.createGraphics()
    Graphics2D.setRenderingHint(g, RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR)
    Graphics2D.drawImage(g, img, 0, 0, w, h, None)
    Graphics2D.dispose(g)
    return out


def draw_picture(graphics, img, shrunk, k):
    """Draw img at the current origin, scaled by k (screen px per picture px), sharp at any k."""
    g = _G(graphics)
    pic, f = shrunk.get(img, k)
    old = g.getTransform()
    g.scale(1.0 / f, 1.0 / f)
    g.drawImage(pic, 0, 0, None)
    g.setTransform(old)


def cross(graphics, x, y, r, colour, k, width=2.0):
    """A cross of radius r screen pixels at image point (x, y), line width in screen pixels (k = scale)."""
    g = _G(graphics)
    g.setColor(colour)
    g.setStroke(BasicStroke(float(width / k)))
    rr = r / k
    g.drawLine(int(round(x - rr)), int(round(y)), int(round(x + rr)), int(round(y)))
    g.drawLine(int(round(x)), int(round(y - rr)), int(round(x)), int(round(y + rr)))


def image_window(title, image, html, overlay=None, on_click=None, buttons=(), parent=None):
    """Window: text (html) on top, zoomable image, buttons [(label, fn(window), tooltip)].  Returns (frame, view)."""
    f = JFrame(title)
    f.setDefaultCloseOperation(WindowConstants.DISPOSE_ON_CLOSE)
    root = JPanel(BorderLayout(4, 4))
    text = JEditorPane("text/html", "<html><body style='font-family:sans-serif;font-size:11pt'>%s</body></html>" % html)
    text.setEditable(False)
    sp = JScrollPane(text)
    sp.setPreferredSize(Dimension(900, 96))
    root.add(sp, BorderLayout.NORTH)
    view = ImageView(image, overlay, on_click)
    root.add(view, BorderLayout.CENTER)
    b = JPanel(FlowLayout(FlowLayout.RIGHT))
    for item in list(buttons) + [("Close", lambda w: w.dispose(), "Close this window.")]:
        label, fn, tip = item
        btn = JButton(label, actionPerformed=lambda e, fn=fn: fn(f))
        btn.setToolTipText(tip)
        b.add(btn)
    root.add(b, BorderLayout.SOUTH)
    f.setContentPane(root)
    f.pack()
    if parent is not None:
        f.setLocationRelativeTo(parent)
    f.setVisible(True)
    view.info = text
    return f, view


def copy_image(img):
    """Detached copy (camera frames may be reused by the capture thread)."""
    out = BufferedImage(img.getWidth(), img.getHeight(), BufferedImage.TYPE_INT_RGB)
    g = out.createGraphics()
    Graphics2D.drawImage(g, img, 0, 0, None)
    Graphics2D.dispose(g)
    return out


class _Clicked(MouseAdapter):
    def __init__(self, fn):
        MouseAdapter.__init__(self)
        self.fn = fn

    def mouseClicked(self, e):
        self.fn()


def thumbnail(img, side, crop=0.8):
    """Centre square (crop x the shorter side) of an image, scaled to side pixels -> ImageIcon."""
    from java.awt import Image
    from javax.swing import ImageIcon
    w, h = img.getWidth(), img.getHeight()
    k = max(1, int(min(w, h) * crop))
    sub = img.getSubimage((w - k) // 2, (h - k) // 2, k, k)
    return ImageIcon(sub.getScaledInstance(side, side, Image.SCALE_SMOOTH))


def image_grid(title, items, header, parent=None, crop=0.8, side=380, notes=None):
    """Window: a grid of images [(caption, BufferedImage or None, optional error text)], centre squares; click =
    the whole image zoomable (image_window).  notes: {caption: small second line}.  Returns the frame."""
    from java.awt import GridLayout
    from javax.swing import BorderFactory, JLabel, SwingConstants
    f = JFrame(title)
    f.setDefaultCloseOperation(WindowConstants.DISPOSE_ON_CLOSE)
    cols = 3 if len(items) > 4 else 2
    grid = JPanel(GridLayout(0, cols, 8, 8))
    grid.setBorder(BorderFactory.createEmptyBorder(8, 8, 8, 8))
    for item in items:
        cap_text, img = item[0], item[1]
        err = item[2] if len(item) > 2 else None
        cell = JPanel(BorderLayout(2, 2))
        note = (notes or {}).get(cap_text)
        cap = JLabel("<html><b>%s</b>%s</html>" % (cap_text, ("<br><small>%s</small>" % note) if note else ""))
        cap.setPreferredSize(Dimension(side, 44))
        cell.add(cap, BorderLayout.NORTH)
        if img is None:
            lab = JLabel("failed: %s" % (err or "no image"), SwingConstants.CENTER)
            lab.setForeground(Color.RED)
        else:
            lab = JLabel(thumbnail(img, side, crop))
            lab.setToolTipText("Click: the whole picture, zoomable")
            lab.addMouseListener(_Clicked(lambda c=cap_text, i=img: image_window(
                "%s - %s" % (title, c), i, "<b>%s</b>. Wheel = zoom, drag = pan, right click = fit." % c, parent=f)))
        cell.add(lab, BorderLayout.CENTER)
        grid.add(cell)
    root = JPanel(BorderLayout(4, 4))
    head = JEditorPane("text/html", "<html><body style='font-family:sans-serif;font-size:11pt'>%s</body></html>"
                       % header)
    head.setEditable(False)
    root.add(head, BorderLayout.NORTH)
    root.add(JScrollPane(grid), BorderLayout.CENTER)
    f.setContentPane(root)
    f.pack()
    scr = f.getGraphicsConfiguration().getBounds()
    f.setSize(min(f.getWidth() + 30, int(scr.width * 0.95)), min(f.getHeight() + 30, int(scr.height * 0.9)))
    if parent is not None:
        f.setLocationRelativeTo(parent)
    f.setVisible(True)
    return f
