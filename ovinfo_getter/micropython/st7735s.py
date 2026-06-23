# Minimale ST7735S-driver voor het Waveshare 0.96" 160x80 SPI-display.
# Write-only: we sturen alleen data naar het scherm (geen MISO nodig).
#
# Gebruik samen met een framebuf.FrameBuffer in RGB565: teken daarin en stuur
# 'm in één keer naar het scherm met disp.blit(buffer).
#
# >>> AFSTELLEN als het beeld er niet goed uitziet <<<
#   - Beeld verschoven / rand zichtbaar  -> pas xstart / ystart aan.
#   - Beeld gespiegeld of 90deg gedraaid -> pas madctl aan (zie bits hieronder).
#   - Achtergrond wit i.p.v. zwart       -> zet invert=False.
#
# MADCTL-bits: MY=0x80  MX=0x40  MV=0x20 (x/y wisselen)  BGR=0x08 (kleurvolgorde)

import time
from micropython import const

_SWRESET = const(0x01)
_SLPOUT  = const(0x11)
_INVON   = const(0x21)
_INVOFF  = const(0x20)
_DISPON  = const(0x29)
_CASET   = const(0x2A)
_RASET   = const(0x2B)
_RAMWR   = const(0x2C)
_COLMOD  = const(0x3A)
_MADCTL  = const(0x36)


class ST7735S:
    def __init__(self, spi, cs, dc, rst, bl=None, width=160, height=80,
                 xstart=1, ystart=26, madctl=0x68, invert=True):
        self.spi = spi
        self.cs = cs
        self.dc = dc
        self.rst = rst
        self.bl = bl
        self.width = width
        self.height = height
        self.xstart = xstart
        self.ystart = ystart
        self._madctl = madctl
        self._invert = invert
        self.init()

    def _cmd(self, c):
        self.cs(0)
        self.dc(0)           # DC laag = commando
        self.spi.write(bytes([c]))
        self.cs(1)

    def _data(self, buf):
        self.cs(0)
        self.dc(1)           # DC hoog = data
        self.spi.write(buf)
        self.cs(1)

    def init(self):
        # Hardware-reset via de RST-pin.
        if self.rst:
            self.rst(1); time.sleep_ms(10)
            self.rst(0); time.sleep_ms(10)
            self.rst(1); time.sleep_ms(120)
        self._cmd(_SWRESET); time.sleep_ms(150)   # software-reset
        self._cmd(_SLPOUT);  time.sleep_ms(150)   # uit slaapstand
        self._cmd(_COLMOD);  self._data(bytes([0x05]))          # 16-bit kleur
        self._cmd(_MADCTL);  self._data(bytes([self._madctl]))  # orientatie
        self._cmd(_INVON if self._invert else _INVOFF)          # inversie
        self._cmd(_DISPON);  time.sleep_ms(100)   # scherm aan
        if self.bl:
            self.bl(1)        # backlight aan

    def _set_window(self, x0, y0, x1, y1):
        # Tel de offset van dit paneel erbij op (zichtbaar gebied zit niet op 0,0).
        x0 += self.xstart; x1 += self.xstart
        y0 += self.ystart; y1 += self.ystart
        self._cmd(_CASET); self._data(bytes([0, x0, 0, x1]))  # kolommen
        self._cmd(_RASET); self._data(bytes([0, y0, 0, y1]))  # rijen
        self._cmd(_RAMWR)                                     # nu volgt pixeldata

    def blit(self, buf):
        """Stuurt een complete RGB565-framebuffer (width*height*2 bytes) naar het scherm."""
        self._set_window(0, 0, self.width - 1, self.height - 1)
        self.cs(0)
        self.dc(1)
        self.spi.write(buf)
        self.cs(1)
