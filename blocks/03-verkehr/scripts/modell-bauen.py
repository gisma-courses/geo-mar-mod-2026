#!/usr/bin/env python3
"""Build the self-contained NetLogo-Web corridor model from its readable .nls source."""
from pathlib import Path
import xml.etree.ElementTree as ET
import html
import re

HERE = Path(__file__).resolve().parent
root = ET.Element('model', version='NetLogo 7.0.0', snapToGrid='true')
ET.SubElement(root, 'code').text = '__NETLOGO_CODE__'
widgets = ET.SubElement(root, 'widgets')

def widget(tag, **attrs):
    return ET.SubElement(widgets, tag, {k: str(v) for k, v in attrs.items()})

widget('view', x=240, y=65, width=840, height=525, patchSize=15, minPxcor=0, maxPxcor=55,
       minPycor=-17, maxPycor=17, wrappingAllowedX='false', wrappingAllowedY='false',
       frameRate=15, fontSize=10, showTickCounter='true', tickCounterLabel='Ticks', updateMode=1)
for x,y,w,label,command,forever in [
    (10,10,90,'Setup','setup',False),(110,10,115,'Start / Stopp','go',True),
    (240,10,210,'A: zwei Mischspuren','mischverkehr',False),
    (460,10,265,'B: eine Spur für Bus + Rad','busvorrang',False),
    (735,10,130,'Ein Schritt','go',False),
    (875,10,225,'Nächster Tag (Lernen)','neuer-tag',False)]:
    widget('button',x=x,y=y,width=w,height=40,display=label,kind='Observer',
           forever=str(forever).lower(),disableUntilTicks='false').text=command
for i,(name,label,lo,hi,value,step) in enumerate([
    ('anzahl-personen','Längsverkehr: Personen',20,400,120,20),
    ('bus-anteil','Busanteil Personen (%)',0,100,40,5),
    ('rad-anteil','Radanteil Personen (%)',0,100,10,5),
    ('personen-pro-tick','Zufluss Personen / Tick',1,8,3,1),
    ('bus-takt','Bus-Takt (Ticks)',5,40,15,5),
    ('stellplaetze','Pkw-Stellplätze am Ziel',5,60,20,5)]):
    widget('slider',x=10,y=60+i*58,width=215,height=50,variable=name,display=label,
           min=lo,max=hi,default=value,step=step,direction='Horizontal')
widget('switch',x=10,y=415,width=215,height=40,variable='bus-vorrang?',display='Spurwidmung ab Setup',on='false')
widget('switch',x=10,y=465,width=215,height=40,variable='lernen?',display='Stufe 3: Lernen ab Setup',on='false')
for j,(label,expression) in enumerate([
 ('Tag','tag'),('Pkw-Wege heute / Basis','word (count reisende with [verkehrsmittel = "pkw"]) " / " basis-pkw'),
 ('50%-Ziel: Pkw-Wege','ifelse-value (basis-pkw = 0) ["--"] [basis-pkw / 2]'),('Pkw-Reduktion (%)','ifelse-value (basis-pkw = 0) ["--"] [precision pkw-reduktion 1]'),
 ('Erfahrung positiv / negativ','word (count reisende with [tages-gefuehl > 0]) " / " count reisende with [tages-gefuehl < 0]')]):
    widget('monitor',x=10,y=520+j*65,width=215,height=55,fontSize=11,display=label,precision=1).text=expression
widget('slider',x=10,y=855,width=215,height=50,variable='fuss-takt',display='Fuß-Zufluss: Abstand Ticks',min=2,max=16,default=8,step=2,direction='Horizontal')
widget('slider',x=10,y=915,width=215,height=50,variable='gehweg-breite',display='Gehweg: Plätze je Abschnitt',min=1,max=3,default=1,step=1,direction='Horizontal')
rows=[
 [('Ankunft Pkw','angekommen "pkw"'),('Ankunft Bus','angekommen "bus"'),('Ankunft Rad','angekommen "rad"'),
  ('Fuß: angekommen / 24','count fussgaenger with [zustand = "angekommen"]'),('Längswege offen','plan-personen - angekommen "pkw" - angekommen "bus" - angekommen "rad"')],
 [('Reisezeit Pkw (Ticks)','reisezeit-anzeige "pkw"'),('Reisezeit Bus (Ticks)','reisezeit-anzeige "bus"'),('Reisezeit Rad (Ticks)','reisezeit-anzeige "rad"'),
  ('Fuß: Wartezeit (Ticks)','precision fuss-wartezeit 1'),('Bilanz / Raum stimmen?','word bilanz-ok? " / " raum-ok?')],
 [('Pkw geparkt / Plätze','word (parkend "pkw") " / " plan-parken'),('Rad abgestellt / Plätze','word (parkend "rad") " / 30"'),
  ('Zulauf außerhalb: Fzg','vor-netz'),('Bus: mittlere Belegung','ifelse-value (busse-angekommen = 0) ["--"] [precision (bus-personen-befoerdert / busse-angekommen) 1]'),
  ('Alle Personen am Ziel?','fertig?')]
]
rows.append([
 ('Unterwegs zu Fuß','count reisende with [zustand = "zu-fuss"]'),
 ('Parksuchende Pkw','count fahrzeuge with [phase = "park-suche"]'),
 ('Rad auf eigenem Weg','count fahrzeuge with [phase = "strasse" and radweg? and position-laengs > 12]'),
 ('Fuß: Ampel / eigener Steg','word (count fussgaenger with [fuss-route = "ampel"]) " / " count fussgaenger with [fuss-route = "steg"]'),
 ('Mittlere Pkw-Suchzeit','ifelse-value (angekommen "pkw" = 0) ["--"] [precision (mean [suchzeit] of reisende with [verkehrsmittel = "pkw" and zustand = "angekommen"]) 1]')])
for j,row in enumerate(rows):
    for i,(label,expression) in enumerate(row):
        widget('monitor',x=240+i*175,y=615+j*70,width=165,height=60,fontSize=11,display=label,precision=1).text=expression
plots=[
 ('Angekommene Personen','Personen',[('Pkw',-2674135,'plot angekommen "pkw"'),('Bus',-10899396,'plot angekommen "bus"'),('Rad',-13345367,'plot angekommen "rad"')]),
 ('Warten im Zulauf und zu Fuß','Anzahl',[('Fahrzeuge',-2674135,'plot vor-netz'),('Fußpersonen',-8630108,'plot count fussgaenger with [zustand = "wartet"]')]),
 ('Belegter Abstellraum (Lehrwerte)','m²',[('Pkw',-2674135,'plot 12.5 * parkend "pkw"'),('Rad',-13345367,'plot 1.5 * parkend "rad"')])]
for i,(title,yaxis,pens) in enumerate(plots):
    plot=widget('plot',x=240+i*290,y=905,width=280,height=210,display=title,xAxis='Ticks',yAxis=yaxis,
                xMin=0,xMax=300,yMin=0,yMax=10,autoPlotX='true',autoPlotY='true',legend='true')
    ET.SubElement(plot,'setup');ET.SubElement(plot,'update')
    for label,color,cmd in pens:
        pen=ET.SubElement(plot,'pen',display=label,interval='1.0',mode='0',color=str(color),legend='true')
        ET.SubElement(pen,'setup');ET.SubElement(pen,'update').text=cmd
for i,(title,yaxis,pens) in enumerate([
 ('Modal Split und 50-Prozent-Ziel','Personenwege (%)',[('Pkw',-2674135),('Bus',-10899396),('Rad',-13345367),('Pkw-Ziel',-16777216)]),
 ('Positive und negative Erfahrungen','Personen',[('Positiv',-10899396),('Negativ',-2674135)])]):
    plot=widget('plot',x=10+i*555,y=1130,width=540,height=235,display=title,xAxis='Tag',yAxis=yaxis,
      xMin=1,xMax=8,yMin=0,yMax=100,autoPlotX='true',autoPlotY='true',legend='true')
    ET.SubElement(plot,'setup');ET.SubElement(plot,'update')
    for label,color in pens:
        pen=ET.SubElement(plot,'pen',display=label,interval='1.0',mode='0',color=str(color),legend='true')
        ET.SubElement(pen,'setup');ET.SubElement(pen,'update')
widget('output',x=10,y=1390,width=1100,height=270,fontSize=14)
ET.SubElement(root,'info').text='''## DREI STUFEN UND DAS 50-PROZENT-ZIEL
Stufe 1/2: Lernen aus; feste Personenanteile und A/B-Straßenraumvergleich.
Stufe 3: Lernen einschalten, Setup, einen Tag beenden, Nächster Tag (Lernen), Start.
Dieselben Personen behalten Ziel, Anspruch, Erinnerungen und verkehrsmittelspezifische
positive/negative Affekte. Es gibt keine automatische tägliche Zielquote. Jeder neue Tag beginnt mit leeren
Straßen und geleerten Stellplätzen; eine Nacht mit Abreise wird idealisiert angenommen.
Alle drei Verkehrsmittel gelten vereinfacht für jede Person als verfügbar.
Die Pkw-Basis ist die erste vorgegebene Verteilung. 50% weniger bedeutet halb so viele
Pkw-Wege bei gleicher Gesamtzahl, im Modell genau eine Person je Pkw. Das ist weder
50 Prozentpunkte weniger noch automatisch eine Zunahme von Zufriedenheit.

## LERN- UND EMOTIONSANNAHMEN
Jede Person hat ein Zeitbudget von 110 bis 190 Ticks. Innerhalb des Budgets gilt die
Erfahrung als positiv, sonst negativ: eine gesetzte Schelling-artige Anspruchsschwelle,
keine gemessene Emotion. Eigene Erwartungen werden mit 0,7 alt + 0,3 erlebt aktualisiert.
Der Affekt je Verkehrsmittel verändert sich um +/-0,25 (begrenzt auf -1 bis +1).
Erinnerte Kosten = erwartete Zeit minus 15 * Affekt; Pkw zusätzlich Gewohnheitsbonus 8.
Zufriedene bleiben überwiegend. Unzufriedene wählen die niedrigsten erinnerten Kosten.
Rotierend erkunden 10% eine andere Alternative. Nur eigene benutzte Alternativen werden
aktualisiert. Unerprobte Alternativen bleiben zunächst auf ihrer unbelasteten Schätzung.
Die 50%-Linie ist ein Prüfziel, keine in den Code eingebaute Erfolgsgarantie.

## MOVE 35 ALS RAHMEN

Marburger Mobilitäts- und Verkehrskonzept 2035, Endbericht Juni 2023:
Busbevorrechtigung (C1.4, S. 103 f.), Fuß-/Radverkehr und Parkraumbewirtschaftung liefern die
Fragestellung. Die Spurwidmung ist eine gesetzte Lehrmaßnahme, kein Nachweis einer
konkreten durchgängigen Bus-/Radspur in Marbach oder einer bestimmten Brückenplanung.

## MARBURGER TOPOLOGIE

Westlicher Zulauf, gemeinsamer Talabschnitt, getrennte Ziele Kernstadt und Lahnberge.
Jeder dritte Personenweg führt zur Kernstadt, die übrigen zum östlichen Zielraum.
Eine knappe gemeinsame Querung liegt auf dem Lahnberg-Zweig. Der Radverkehr bewegt
sich am Anstieg ab Wegzelle 30 nur alle drei statt alle zwei Ticks. Keine GIS-Karte,
keine Steigungsmessung; die räumlichen und zeitlichen Parameter sind Lehrannahmen.
Kernstadt und Lahnberge haben getrennte Zielstellplätze (hälftig geteilt).

## REFERENZREISEZEIT
Die Referenz ist eine unabhängige Rechnung derselben Route mit gleicher Signalfolge
und Geschwindigkeit, ohne andere Fahrzeuge und ohne Parkplatzmangel. Sie schließt
die vorgegebene Wartezeit auf die Busabfahrt ein. Mehrzeit = tatsächliche Personenreisezeit
minus Referenz. Zusätzliche Referenzagenten befinden sich nicht im Verkehrsraum.

Quelle: Planersocietät, MoVe 35, Endbericht Juni 2023, S. 35 f. und 103 f.

## FRAGE UND EINSTIEG
Wie verteilt eine konkrete Straßenraummaßnahme Reisezeit und Platz zwischen Pkw,
Bus, Rad und querendem Fußverkehr? A und B bei gleichen Eingaben vollständig laufen
lassen. Die A/B-Ergebnisse bleiben unten über Setup hinweg erhalten. Unterschiedliche
Eingaben werden gekennzeichnet. Die seitlichen Monitore zeigen den laufenden Zustand.

## MASSNAHME UND REAKTIVE REGELN
A: Zwei gleichgerichtete Mischspuren. Beim Start wählt jedes Fahrzeug die geringer
belastete Spur (Belegung einschließlich vorgelagertem Vorrat). B: Eine davon wird
Bus und Rad vorbehalten; Pkw dürfen dort nicht einfahren. Kein Fahrzeug wechselt
später die Spur. Busse fahren tatsächlich durch den verfügbaren Raum. Räder auf einer gemeinsamen
Spur können sie verzögern; Räder auf dem eigenen Weg tun dies nicht. Vorrang ist keine Sonderabfertigung und keine Teleportation.

## WEGEKETTE UND PARKPLATZSUCHE
Das Ziel ist ein Gebäude, nicht der Stellplatz. Pkw fahren, suchen zwischen einem nahen
und einem ferneren Parkbereich, stellen ab und werden zu Fußgängern. Der lokale
Parksuchraum fasst höchstens sechs Pkw je Zielgebiet. Ist er voll, staut die Straße.
Eine Suche benötigt vier Ticks für den ersten Bereich; bei Vollbelegung wird nach sechs
Ticks der andere Bereich geprüft. Ein ferner Stellplatz führt zu einem längeren Fußweg.
Räder werden abgestellt, Busfahrgäste steigen aus; auch sie gehen den letzten Abschnitt.
Erst danach stehen Ankunft und positive/negative Erfahrung fest.
Das Fahrzeug bleibt bis nach Zielankunft, einer Aktivität von 120 Ticks und einem
idealisierten Rückweg abgestellt. Diese Rückreise wird nur in der Belegungsdauer geführt.
Ein Pkw/Rad belegt eine Fahrbahnlängszelle, ein Bus zwei. Kein Überlappen auf derselben
Fahrbahn. Zwei Drittel der Personen kennen für das Rad einen getrennten Weg ab Zelle 12;
dieser benutzt weder die Motorampel noch die knappe Motorquerung. Räder sind dadurch
nicht ausschließlich langsamere Vorderfahrzeuge für Busse: Sie beanspruchen keinen
Pkw-Stellplatz und können Motorverkehrsflächen entlasten.

## FUSSWEGE UND ALTERNATIVEN
Netz bedeutet hier nur die dargestellten Verbindungen und Knoten des Ausschnitts.
Außerhalb wartende Fahrzeuge können erst einfahren, wenn auf ihrer Zufahrt Platz ist.
Eine Furt ist eine Straßenquerung; im Modell heißt sie jetzt Fußgängerampel.
24 zusätzliche Fußpersonen gehen einen schmalen Marbach-artigen Gehweg entlang.
Ein Abschnitt fasst je Richtung die eingestellte Zahl von Personen. Nur bei Belegung
wird gewartet. Danach wird zwischen Ampelweg und einer unabhängigen Stegverbindung
anhand erwarteter Wartezeit und Weglänge gewählt. Wer den eigenen Weg nutzt, wartet
nicht an der Autoampel. Die Querungsgruppe betritt die geräumte Fahrbahn in der Freigabe.
Auch aussteigende Pkw-, Bus- und Radreisende gehen; die letzten Zielzugänge haben
begrenzte Kapazität. Hauptverkehrsmittel bleibt die ursprüngliche Hauptetappe;
ein Fußabschnitt erzeugt keinen zweiten Personenweg im Modal Split.

## MASSSTAB UND LAENGEN
Die Zeichnung ist eine topologische Übersicht, keine Karte mit einheitlichem Pixelmaßstab.
Die Weglänge wird als Kantenwert geführt: ein Gehabschnitt entspricht im Lehrfall 5 m,
eine Weiterbewegung alle vier Ticks. Pkw-Nahparken: 8 Grundabschnitte, Fernparken: 20;
Bus: 6, Rad: 2; individuelle und Zielzuschläge kommen hinzu. Das ergibt unterschiedliche
letzte Fußwege, statt die Menschen am Parkplatz verschwinden zu lassen. Die Zeitwerte
bleiben Lehrticks und sind nicht als gemessene Minuten einer Michelbach-Campus-Fahrt
zu verstehen. Parkflächen: 12,5 m²/Pkw und 1,5 m²/Rad ohne Zufahrten, gesetzte Lehrwerte.

## WAHL, ZEIT UND GRENZEN
Modal Split bedeutet hier Personenwegeanteile (Pkw, Bus, Rad), nicht Fahrzeuganteile.
In Stufe 1 sind die Anteile vorgegeben; Stufe 3 verändert sie durch eigene Erfahrungen und Lernen.
Alle Längsreisenden unternehmen genau eine Fahrt. Reisezeit vom Eintritt der Person
in die Nachfrage bis zum Ziel, einschließlich Bus- und Vor-Netz-Wartezeiten.
Während des Laufs nur bereits Angekommene im Mittelwert. Ein Tick ist eine abstrakte
Lehrzeiteinheit. Zwei Läufe sind deterministisch reproduzierbar. Einstellungen gelten
ab Setup. Keine reale Marburger Netztopologie, kein Fahrplan, keine Emissionen.
Das Modell endet, wenn sämtliche Längs- und Querungswege abgeschlossen sind.
'''
shapes=ET.SubElement(root,'turtleShapes')
for name in ['default','fahrzeug']:
    shape=ET.SubElement(shapes,'shape',name=name,rotatable='true',editableColorIndex='0')
    ET.SubElement(shape,'rectangle',color='-1920102913',filled='true',marked='true',startX='65',startY='20',endX='235',endY='280')
    ET.SubElement(shape,'rectangle',color='-1',filled='true',marked='false',startX='85',startY='40',endX='215',endY='85')
shape=ET.SubElement(shapes,'shape',name='rad',rotatable='false',editableColorIndex='0')
for x in [20,180]: ET.SubElement(shape,'circle',x=str(x),y='155',diameter='100',color='-1920102913',filled='false',marked='true')
for a,b,c,d in [(70,205,150,100),(150,100,230,205),(70,205,230,205)]:
    ET.SubElement(shape,'line',startX=str(a),startY=str(b),endX=str(c),endY=str(d),color='-1920102913',marked='true')
shape=ET.SubElement(shapes,'shape',name='person',rotatable='false',editableColorIndex='0')
ET.SubElement(shape,'circle',x='105',y='15',diameter='90',color='-1920102913',filled='true',marked='true')
for a,b,c,d in [(150,100,150,210),(150,210,80,290),(150,210,220,290),(70,140,230,140)]:
    ET.SubElement(shape,'line',startX=str(a),startY=str(b),endX=str(c),endY=str(d),color='-1920102913',marked='true')
ET.SubElement(root,'linkShapes')
ET.SubElement(root,'previewCommands').text='setup repeat 70 [go]'
ET.indent(root,space='  ')
code=(HERE/'verkehr-stufe1.nls').read_text(encoding='utf-8')
xml=ET.tostring(root,encoding='unicode',xml_declaration=True)
xml=xml.replace('__NETLOGO_CODE__','<![CDATA['+code.replace(']]>',']]]]><![CDATA[>')+']]>')
# The Web XML importer also needs monitor expressions with comparison operators in CDATA.
xml=re.sub(r'<monitor([^>]*)>(.*?)</monitor>', lambda m: '<monitor'+m.group(1)+'><![CDATA['+html.unescape(m.group(2)).replace(']]>',']]]]><![CDATA[>')+']]></monitor>', xml, flags=re.S)
(HERE/'verkehr-stufe1.nlogox').write_text(xml,encoding='utf-8')
print('scripts/verkehr-stufe1.nlogox')
