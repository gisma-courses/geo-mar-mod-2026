#!/usr/bin/env python3
"""Build the NetLogo file and its offline Web version from the session source."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

scripts = Path(__file__).resolve().parent
models = scripts.parent / "models"
name = "verkehr-sitzung2"

root = ET.Element("model", version="NetLogo 7.0.0", snapToGrid="true")
ET.SubElement(root, "code").text = "__CODE__"
widgets = ET.SubElement(root, "widgets")


def widget(tag, **attributes):
    return ET.SubElement(widgets, tag, {key: str(value) for key, value in attributes.items()})


for x, width, var, label, low, high, default, step in [
    (10, 168, "bustakt", "Bustakt (Ticks)", 8, 48, 24, 1),
    (188, 219, "gebuehr", "Parkgebühr (Kostenpunkte)", 0, 32, 0, 1),
    (417, 216, "busalternative", "Busalternative (% der Pkw)", 0, 100, 60, 5),
]:
    widget("slider", x=x, y=8, width=width, height=50, variable=var, display=label,
           min=low, max=high, default=default, step=step, direction="Horizontal")
widget("switch", x=643, y=8, width=179, height=50, variable="wahl-anpassen?",
       display="Wahl anpassbar?", on="false")
for x, title, action, forever in [(10, "A laden", 'lade-fall "A"', "false"),
                                  (145, "B laden", 'lade-fall "B"', "false"),
                                  (280, "Start / Stopp", "go", "true")]:
    widget("button", x=x, y=68, width=125, height=38, display=title,
           kind="Observer", forever=forever, disableUntilTicks="false").text = action

widget("view", x=10, y=116, width=812, height=396, patchSize=12,
       minPxcor=0, maxPxcor=66, minPycor=0, maxPycor=32,
       wrappingAllowedX="false", wrappingAllowedY="false",
       frameRate=22, fontSize=13, showTickCounter="false",
       tickCounterLabel="Ticks", updateMode=1)
widget("output", x=10, y=521, width=812, height=205, fontSize=12)

ET.SubElement(root, "info").text = """## MoVe 35 · Sitzung 2
Bustakt, Parkgebühr und Busalternative einstellen. Mit A laden oder B laden
werden die Zahlen für diesen Vergleichsfall übernommen. Mit Start / Stopp
den Lauf starten. Ein vollständiger Lauf ersetzt das Ergebnis seines eigenen
Speicherplatzes. Das Ergebnis des anderen Platzes bleibt stehen.

Mit fester Wahl bleiben 60 Pkw-Wege vorgegeben. Bei anpassbarer Wahl können
die ursprünglichen Pkw-Personen mit Busalternative anhand der gesetzten
Kosten zwischen Pkw und Bus wählen. Der Prozentwert gilt je Zielgruppe.

## Lehrnetz
Marbach/Ketzerbach als beengter Abschnitt mit je einem Fahrstreifen pro Richtung.
Drei Wegegruppen à 40 Personen: westliche Ortsteile → Innenstadt, westliche Ortsteile
→ Lahnberge, Tal → Pharmastandorte. Der ostwärtige Ast fasst Querung und Aufstieg
zusammen. Alle Zeiten, Mengen, Stellplätze und Kostenpunkte sind Lehrannahmen.

Reisezeit beginnt mit der Freigabe und endet nach der Fußetappe. Die Zielmarke
liegt bei 30 Pkw-Wegen gegenüber 60 in der Ausgangslage. Die anpassbare Wahl
vergleicht geplante Zeit, Gewohnheit und Gebühren. Sie verwendet keine später
erlebten Stauzeiten. Für die Arbeitsaufträge siehe die Kursseite zu Sitzung 2.
"""

shapes = ET.SubElement(root, "turtleShapes")
for shape_name in ["default", "punkt", "fahrzeug"]:
    shape = ET.SubElement(shapes, "shape", name=shape_name, rotatable="true", editableColorIndex="0")
    if shape_name == "fahrzeug":
        ET.SubElement(shape, "rectangle", color="-1920102913", filled="true", marked="true",
                      startX="55", startY="5", endX="245", endY="295")
        ET.SubElement(shape, "rectangle", color="-1", filled="true", marked="false",
                      startX="82", startY="35", endX="218", endY="75")
    else:
        ET.SubElement(shape, "circle", x="0", y="0", diameter="300",
                      color="-1920102913", filled="true", marked="true")

ET.SubElement(root, "linkShapes")
ET.SubElement(root, "previewCommands").text = "setup repeat 35 [go]"
ET.indent(root, space="  ")
xml = ET.tostring(root, encoding="unicode", xml_declaration=True)
code = (scripts / (name + ".nls")).read_text()
xml = xml.replace("__CODE__", "<![CDATA[" + code.replace("]]>", "]]]]><![CDATA[>") + "]]>")
(scripts / (name + ".nlogox")).write_text(xml)

template = (models / "verkehr.html").read_text()
embedded = re.search(r'(<script\b[^>]*\bid="nlogo-code"[^>]*>)[\s\S]*?(</script\s*>)', template)
if embedded is None:
    raise ValueError("The offline runtime has no embedded NetLogo model.")
opening = re.sub(r'data-filename="[^"]*"', f'data-filename="{name}"', embedded[1])
standalone = template[:embedded.start()] + opening + xml + embedded[2] + template[embedded.end():]
style = """<style>
body {overflow:auto!important;}
.verkehr-eingebettet body {overflow:hidden!important;}
[aria-label="File Options"], #authoring-lock, #tabs-position {display:none!important;}
.verkehr-eingebettet .netlogo-tab-area,
.verkehr-eingebettet .netlogo-export-wrapper,
.verkehr-eingebettet .netlogo-speed-slider {display:none!important;}
</style>
<script>
if (window.parent !== window) document.documentElement.classList.add('verkehr-eingebettet');
</script>
"""
standalone = standalone.replace("</head>", style + "</head>", 1)
(models / (name + ".html")).write_text(standalone)
