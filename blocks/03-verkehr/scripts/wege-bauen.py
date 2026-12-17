#!/usr/bin/env python3
"""Build the small session-2 NetLogo model and reuse the offline Web runtime.

The original course model supplies only the vendored NetLogo Web runtime. Its
embedded XML is replaced completely; no compiled model code is carried across.
Run from any directory. No network connection or NetLogo extension is needed.
"""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
BLOCK = HERE.parent


def build():
    root = ET.Element('model', version='NetLogo 7.0.0', snapToGrid='true')
    ET.SubElement(root, 'code').text = '__CODE__'
    widgets = ET.SubElement(root, 'widgets')

    def widget(tag, **attrs):
        return ET.SubElement(widgets, tag, {k: str(v) for k, v in attrs.items()})

    for x, width, title, command in [
        (10, 190, '1 · Hinweg neu', 'hinweg'),
        (210, 190, '2 · Rückweg neu', 'rueckweg'),
        (410, 200, 'Ein Abschnitt', 'go'),
    ]:
        widget('button', x=x, y=10, width=width, height=44, display=title,
               kind='Observer', forever='false', disableUntilTicks='false').text = command
    widget('view', x=10, y=65, width=880, height=560, patchSize=8,
           minPxcor=0, maxPxcor=109, minPycor=0, maxPycor=69,
           wrappingAllowedX='false', wrappingAllowedY='false',
           frameRate=10, fontSize=14, showTickCounter='false',
           tickCounterLabel='Abschnitt', updateMode=1)
    widget('output', x=10, y=640, width=880, height=100, fontSize=13)
    ET.SubElement(root, 'info').text = '''## Sitzung 2: Welche Wege gibt das Netz vor?
Ein Agent, ein Ziel, gerichtete Straßen. Klicke Ein Abschnitt, um jeweils genau
einen Übergang nachzuvollziehen. Hinweg neu beginnt am nördlichen Modelleingang;
Rückweg neu beginnt am Ziel und sucht den Weg zurück nach Norden. Blau und Orange
bleiben vergleichbar, bis Hinweg neu das Netz zurücksetzt.

## Modellieren statt Regler bedienen
Im Code steht zuerst netz-bauen. Jede Zeile verbinde erzeugt genau eine erlaubte
Richtung. Prüfe die auskommentierte Test-Auffahrt: Welche Rückfahrt erwartest du?
Entferne die beiden Semikolons dieser Zeile, kompiliere den Code neu und beginne
mit Hinweg neu. Prüfe dann Rückweg neu. Stelle anschließend den Ausgangscode wieder her.

## Bezug und Abstraktion
MoVe 35 liefert die Frage nach Erreichbarkeit und Belastungen. Die vom Lehrenden
bereitgestellte vorläufige Skizze liefert das Anschlussprinzip. Das Netz ist eine
bewusst synthetische, gerichtete Lehrabstraktion: A und B bezeichnen keine realen
Anschlussstellen. Ortsteile, Bahn und Lahn sind hier nicht geografisch verortet.
Die gedachte Verbindung zwischen Abfahrt und Ziel fasst Straßenabschnitte zusammen.
Das Modell ist kein vollständiger Istzustand Marburgs und keine Routenempfehlung.

## Aussagegrenze
Die Suche minimiert die Zahl der dargestellten Netzabschnitte, nicht Zeit oder
Kilometer. Zeichnungslängen und Klicks sind keine Messwerte. Es gibt keine Nachfrage,
Kapazitäten, Staus, Verkehrsmittelwahl oder Lernprozesse. Eine bessere Verbindung
im Testnetz ist eine geänderte Netzannahme, kein belegtes Bauvorhaben. Zusätzliche
Fahrten, Emissionen und Lärm werden nicht berechnet.
'''
    shapes = ET.SubElement(root, 'turtleShapes')
    for name in ['default', 'circle']:
        shape = ET.SubElement(shapes, 'shape', name=name, rotatable='true', editableColorIndex='0')
        ET.SubElement(shape, 'circle', x='0', y='0', diameter='300', color='-1920102913', filled='true', marked='true')
    shape = ET.SubElement(shapes, 'shape', name='fahrpfeil', rotatable='true', editableColorIndex='0')
    poly = ET.SubElement(shape, 'polygon', color='-1920102913', filled='true', marked='true')
    for x, y in [(150, 0), (285, 280), (150, 225), (15, 280)]:
        ET.SubElement(poly, 'point', x=str(x), y=str(y))
    # Desktop NetLogo supplies a missing default link shape implicitly. NetLogo
    # Web does not: its renderer throws on the first link and leaves the entire
    # agent layer blank. Include the shape and its direction indicator explicitly.
    link_shapes = ET.SubElement(root, 'linkShapes')
    link_shape = ET.SubElement(link_shapes, 'shape', name='default', curviness='0.0')
    lines = ET.SubElement(link_shape, 'lines')
    for offset, visible, pattern in [('-0.2', False, [0.0, 1.0]),
                                     ('0.0', True, [1.0, 0.0]),
                                     ('0.2', False, [0.0, 1.0])]:
        line = ET.SubElement(lines, 'line', x=offset, visible=str(visible).lower())
        for value in pattern:
            ET.SubElement(line, 'dash', value=str(value))
    indicator = ET.SubElement(link_shape, 'indicator')
    arrow = ET.SubElement(indicator, 'shape', name='link direction',
                          rotatable='true', editableColorIndex='0')
    for end_x in [90, 210]:
        ET.SubElement(arrow, 'line', startX='150', startY='150',
                      endX=str(end_x), endY='180', color='-1920102913', marked='true')
    ET.SubElement(root, 'previewCommands').text = 'setup repeat 3 [go]'
    ET.indent(root, space='  ')
    xml = ET.tostring(root, encoding='unicode', xml_declaration=True)
    code = (HERE / 'wege-satelliten.nls').read_text()
    xml = xml.replace('__CODE__', '<![CDATA[' + code.replace(']]>', ']]]]><![CDATA[>') + ']]>')
    target = HERE / 'wege-satelliten.nlogox'
    target.write_text(xml)

    template = (BLOCK / 'models/verkehr.html').read_text()
    pattern = r'(<script\b[^>]*\bid="nlogo-code"[^>]*>)[\s\S]*?(</script\s*>)'
    match = re.search(pattern, template)
    if not match:
        raise ValueError('Embedded NetLogo XML not found in offline runtime')
    opening = re.sub(r'data-filename="[^"]*"', 'data-filename="wege-satelliten"', match[1])
    standalone = template[:match.start()] + opening + xml + match[2] + template[match.end():]
    standalone = standalone.replace('<html lang="en">', '<html lang="de">', 1)
    standalone = standalone.replace('</head>', '''<style>
/* Session 2 exposes its three task controls. Code remains available in a full tab. */
body {overflow:auto!important;}
.wege-eingebettet body {overflow:hidden!important;}
.netlogo-speed-slider, [aria-label="File Options"],
#authoring-lock, #tabs-position {display:none!important;}
.wege-eingebettet .netlogo-tab-area,
.wege-eingebettet .netlogo-export-wrapper {display:none!important;}
</style>
<script>
if (window.parent !== window) document.documentElement.classList.add('wege-eingebettet');
</script></head>''', 1)
    (BLOCK / 'models/wege-satelliten.html').write_text(standalone)
    print(target.relative_to(BLOCK))
    print('models/wege-satelliten.html')


if __name__ == '__main__':
    build()
