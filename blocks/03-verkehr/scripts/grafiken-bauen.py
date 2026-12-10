#!/usr/bin/env python3
"""Create matching editable draw.io diagrams and projector-friendly SVG exports."""
from pathlib import Path
import xml.etree.ElementTree as ET

DEST = Path(__file__).resolve().parents[1] / 'images'
DEST.mkdir(exist_ok=True)
NS='http://www.w3.org/2000/svg'
INK='#142d43'; BLUE='#146b82'; ORANGE='#b94724'; PURPLE='#713c8c'

class Diagram:
    def __init__(self,name,title,desc):
        self.name=name;self.title=title;self.desc=desc;self.nodes=[];self.edges=[]
    def box(self,x,y,w,h,text,fill='#edf3f7',color=INK,size=30,border=INK):
        self.nodes.append((x,y,w,h,text,fill,color,size,border));return self
    def arrow(self,points,label='',dash=False,color=INK,labelpos=None):
        self.edges.append((points,label,dash,color,labelpos));return self
    def save(self):
        mx=ET.Element('mxfile',host='app.diagrams.net',version='26.0.0',type='device')
        d=ET.SubElement(mx,'diagram',name=self.title,id=self.name)
        model=ET.SubElement(d,'mxGraphModel',dx='1280',dy='720',grid='1',gridSize='10',guides='1',
            tooltips='1',connect='1',arrows='1',fold='1',page='1',pageScale='1',pageWidth='1280',pageHeight='720',math='0',shadow='0')
        r=ET.SubElement(model,'root');ET.SubElement(r,'mxCell',id='0');ET.SubElement(r,'mxCell',id='1',parent='0')
        svg=ET.Element('svg',xmlns=NS,width='1280',height='720',viewBox='0 0 1280 720',role='img',**{'aria-labelledby':'title desc'})
        ET.SubElement(svg,'title',id='title').text=self.title
        ET.SubElement(svg,'desc',id='desc').text=self.desc
        ET.SubElement(svg,'rect',width='1280',height='720',fill='white')
        defs=ET.SubElement(svg,'defs')
        for c in [INK,BLUE,ORANGE,PURPLE]:
            marker=ET.SubElement(defs,'marker',id='arrow'+c[1:],viewBox='0 0 10 10',refX='9',refY='5',markerWidth='8',markerHeight='8',orient='auto-start-reverse')
            ET.SubElement(marker,'path',d='M 0 0 L 10 5 L 0 10 z',fill=c)
        def text(parent,x,y,content,size=30,color=INK,anchor='middle'):
            lines=content.split('\n');top=y-(len(lines)-1)*size*.62
            e=ET.SubElement(parent,'text',x=str(x),y=str(top),fill=color,**{'font-family':'Arial, Helvetica, sans-serif','font-size':str(size),'font-weight':'600','text-anchor':anchor})
            for i,line in enumerate(lines): ET.SubElement(e,'tspan',x=str(x),dy='0' if i==0 else str(size*1.24)).text=line
        for i,(points,label,dash,c,lp) in enumerate(self.edges):
            cell=ET.SubElement(r,'mxCell',id='e'+str(i),value=label,edge='1',parent='1',style=f'endArrow=block;endFill=1;strokeColor={c};strokeWidth=4;fontSize=26;fontFamily=Arial;fontColor={c};labelBackgroundColor=#ffffff;dashed={int(dash)};html=0;')
            for endpoint,which,stem in [(points[0],'source','exit'),(points[-1],'target','entry')]:
                ex,ey=endpoint
                for ni,(nx,ny,nw,nh,*_) in enumerate(self.nodes):
                    if nx-1 <= ex <= nx+nw+1 and ny-1 <= ey <= ny+nh+1 and min(abs(ex-nx),abs(ex-nx-nw),abs(ey-ny),abs(ey-ny-nh)) < 1:
                        cell.set(which,'n'+str(ni))
                        cell.set('style',cell.get('style')+f'{stem}X={(ex-nx)/nw};{stem}Y={(ey-ny)/nh};{stem}Perimeter=0;')
                        break
            g=ET.SubElement(cell,'mxGeometry',relative='1',**{'as':'geometry'})
            for a,p in [('sourcePoint',points[0]),('targetPoint',points[-1])]: ET.SubElement(g,'mxPoint',x=str(p[0]),y=str(p[1]),**{'as':a})
            if len(points)>2:
                arr=ET.SubElement(g,'Array',**{'as':'points'})
                for x,y in points[1:-1]: ET.SubElement(arr,'mxPoint',x=str(x),y=str(y))
            attrs={'points':' '.join(f'{x},{y}' for x,y in points),'fill':'none','stroke':c,'stroke-width':'4','marker-end':f'url(#arrow{c[1:]})'}
            if dash: attrs['stroke-dasharray']='12 9'
            ET.SubElement(svg,'polyline',**attrs)
            if label:
                x,y=lp or points[len(points)//2]
                width=max(len(l) for l in label.split('\n'))*14+16;height=len(label.split('\n'))*32+10
                ET.SubElement(svg,'rect',x=str(x-width/2),y=str(y-height/2-12),width=str(width),height=str(height),fill='white')
                text(svg,x,y,label,26,c)
        for i,(x,y,w,h,label,fill,c,size,border) in enumerate(self.nodes):
            cell=ET.SubElement(r,'mxCell',id='n'+str(i),value=label,vertex='1',parent='1',style=f'rounded=1;whiteSpace=wrap;html=0;fillColor={fill};strokeColor={border};strokeWidth=3;fontColor={c};fontSize={size};fontFamily=Arial;fontStyle=1;align=center;verticalAlign=middle;spacing=10;')
            ET.SubElement(cell,'mxGeometry',x=str(x),y=str(y),width=str(w),height=str(h),**{'as':'geometry'})
            ET.SubElement(svg,'rect',x=str(x),y=str(y),width=str(w),height=str(h),rx='10',fill=fill,stroke=border,**{'stroke-width':'3'})
            text(svg,x+w/2,y+h/2+size*.34,label,size,c)
        ET.indent(mx);ET.indent(svg)
        ET.ElementTree(mx).write(DEST/(self.name+'.drawio'),encoding='utf-8',xml_declaration=True)
        ET.ElementTree(svg).write(DEST/(self.name+'.svg'),encoding='utf-8',xml_declaration=True)

D=Diagram('entscheidung','Wie wählen Menschen Verkehrsmittel?','Theoretische Entscheidung und spätere Erfahrungsrückkopplung; Wahl ist in Stufe 1 noch vorgegeben.')
D.box(40,25,1200,75,'Entscheidungstheorie: erwarteter Nutzen statt nur Fahrzeit',size=36)
D.box(40,150,350,120,'Zeit + Geld + Komfort\n→ vergleichbare Kosten',size=30)
D.box(40,340,350,120,'Wissen, Gewohnheit,\nindividuelle Möglichkeiten',size=30)
D.box(490,230,290,150,'Wahl einer Alternative\nPkw / Bus / Rad',fill='#dbedf2',size=32)
D.box(890,230,350,150,'Personenwege zählen\n→ Modal Split',fill='#dbedf2',size=32)
D.arrow([(390,210),(440,210),(440,275),(490,275)])
D.arrow([(390,400),(440,400),(440,340),(490,340)])
D.arrow([(780,305),(890,305)])
D.box(40,560,1200,110,'Stufe 1: Anteile gesetzt.\nStufe 3: Erfahrungen ändern Erinnerungen und die nächste Wahl.',fill='#fff0d9',size=30)
D.save()

D=Diagram('modal-split','Modal Split: Personenwege zählen','45 Personen allein in Pkw und 45 in einem Bus: gleiche Personenanteile, unterschiedliche Fahrzeuganteile. Gesetzte Beispielbelegung.')
D.box(40,25,1200,80,'Modal Split = Anteil eines Verkehrsmittels an den Personenwegen',size=34)
D.box(40,135,1200,65,'Beispiel: 45 allein besetzte Pkw + ein Bus mit 45 Personen',fill='#ffffff',size=30)
D.box(40,250,310,110,'90 Personenwege',fill='#ffffff',size=30)
D.box(380,250,420,110,'50 % Pkw',fill=ORANGE,color='white',border=ORANGE,size=36)
D.box(800,250,420,110,'50 % Bus',fill=BLUE,color='white',border=BLUE,size=36)
D.box(40,410,310,110,'46 Fahrzeuge',fill='#ffffff',size=30)
D.box(380,410,821.74,110,'97,8 % Pkw',fill=ORANGE,color='white',border=ORANGE,size=36)
D.box(1201.74,410,18.26,110,'',fill=BLUE,border=BLUE)
D.box(880,540,340,65,'2,2 % Bus',fill='#ffffff',color=BLUE,size=30)
D.box(40,625,1200,65,'Andere Ankunftsanteile sind noch kein Wechsel des Verkehrsmittels.',fill='#fff0d9',size=30)
D.save()

D=Diagram('massnahme','Die Maßnahme verändert die Nutzung derselben zwei Spuren','A: zwei Mischspuren. B: eine Spur für Bus und Rad; keine zusätzliche Straße. Geschützte Fußgängerfurt und endliches Parkziel in beiden Fällen.')
D.box(40,20,1200,75,'Gleicher Straßenraum – andere Widmung, reale Folgeprobleme',size=36)
D.box(40,125,240,190,'A\nZwei\nMischspuren',size=32)
D.box(320,130,620,75,'Pkw + Bus + Rad →',fill='#e1e4e6',size=32)
D.box(320,230,620,75,'Pkw + Bus + Rad →',fill='#e1e4e6',size=32)
D.box(40,355,240,190,'B\nEine Spur\numwidmen',size=32)
D.box(320,360,620,75,'Bus + Rad →',fill='#dbedf2',border=BLUE,color=BLUE,size=34)
D.box(320,460,620,75,'Pkw →',fill='#e1e4e6',size=34)
D.box(980,130,260,175,'Signal-Furt\nFuß quert',fill='#eee2f4',border=PURPLE,color=PURPLE,size=30)
D.box(980,360,260,175,'Signal-Furt\nFuß quert',fill='#eee2f4',border=PURPLE,color=PURPLE,size=30)
D.arrow([(940,167),(980,167)]);D.arrow([(940,267),(980,267)])
D.arrow([(940,397),(980,397)]);D.arrow([(940,497),(980,497)])
D.box(40,595,1200,100,'Rad entlastet den Motorverkehr und spart Abstellfläche.\nAbstellen ist kein Ankommen: Alle gehen zum Ziel weiter.',fill='#fff0d9',size=30)
D.save()

D=Diagram('wirkungen','Straßenraum, Parken und Rückstau','Wirkungsdiagramm der tatsächlichen Raum- und Zeitbindung. Belegter Parkraum kann die Ankunft blockieren und in die Fahrbahn zurückstauen.')
D.box(40,20,1200,75,'Wo bleiben die Fahrzeuge? Platz bleibt auch nach der Fahrt belegt.',size=36)
D.box(40,170,330,130,'Personennachfrage\n+ feste Verkehrsmittelwahl',size=30)
D.box(475,170,330,130,'Fahrzeuge benötigen\nendlichen Straßenraum',size=30)
D.box(910,170,330,130,'Ankunft benötigt\nfreien Abstellplatz',size=30)
D.arrow([(370,235),(475,235)]);D.arrow([(805,235),(910,235)])
D.box(910,440,330,130,'Platz bleibt belegt\nGehen + Aufenthalt\n+ Rückweg',fill='#fff0d9',size=30)
D.arrow([(1075,300),(1075,440)])
D.box(475,440,330,130,'Ziel blockiert\n→ Rückstau',fill='#fff0d9',size=30)
D.arrow([(910,505),(805,505)],'wenn voll',labelpos=(855,610))
D.arrow([(640,440),(640,300)],'mehr Bindung',labelpos=(640,365))
D.box(40,440,330,130,'Mehr Warten\nund längere Reisezeiten',fill='#fff0d9',size=30)
D.arrow([(475,505),(370,505)])
D.box(40,625,1200,65,'Freigabe von Stellplätzen baut den Rückstau ab; Fuß braucht keinen Fahrzeugstellplatz.',size=28)
D.save()

D=Diagram('zeitschleifen','Zwei Zeitebenen: Bewegung und Entscheidung zwischen Tagen','Durchgezogen die wiederholte Zustandsaktualisierung innerhalb eines Tages; darunter die in Stufe 3 aktive Erfahrungsschleife zwischen Tagen.')
D.box(40,15,1200,75,'Kurze Verkehrsschritte und langsame Verhaltensanpassung trennen',size=34)
D.box(40,140,270,130,'1. Nachfrage\nund Busabfahrt',size=28)
D.box(350,140,270,130,'2. Signal, Platz\nund Bewegung',size=28)
D.box(660,140,270,130,'3. Ankunft\nund Abstellen',size=28)
D.box(970,140,270,130,'4. Zeit t + 1\nneu prüfen',size=28)
for x in [310,620,930]: D.arrow([(x,205),(x+40,205)])
D.arrow([(1105,270),(1105,330),(175,330),(175,270)],'nächster Tick',labelpos=(640,330))
D.box(40,410,350,120,'Stufe 3: Erfahrungen\neines Tages',fill='#fff0d9',size=30)
D.box(465,410,350,120,'Erwartung +\nGewohnheit anpassen',fill='#fff0d9',size=30)
D.box(890,410,350,120,'Neue Wahl\n→ nächster Modal Split',fill='#fff0d9',size=30)
D.arrow([(390,470),(465,470)],dash=True);D.arrow([(815,470),(890,470)],dash=True)
D.arrow([(1065,530),(1065,600),(215,600),(215,530)],'nächster Tag – Lernschleife in Stufe 3',dash=True,labelpos=(640,600))
D.box(40,630,1200,80,'Mikroregeln sind bereits Entscheidungen.\nStufe 3 setzt die Verkehrsmittelwahl aus Erfahrungen um.',fill='#ffffff',size=28)
D.save()


D=Diagram('marburg-topologie','MoVe 35: Tal, Querung und Lahnberge','Schematische Topologie: westlicher Zulauf, gemeinsamer Talabschnitt, getrennte Ziele Kernstadt und Lahnberge. Keine maßstäbliche Karte und keine konkrete Brückenplanung.')
D.box(40,20,1200,75,'MoVe 35: unterschiedliche Wegebeziehungen statt eines Stadtrasters',size=34)
D.box(790,115,130,560,'',fill='#dbedf9',border='#dbedf9')
D.box(40,225,270,140,'Westlicher Zulauf\nMarbach / Ortsteile',size=28)
D.box(415,225,270,140,'Gemeinsamer\nTalabschnitt',size=32)
D.box(740,225,230,140,'Knappe\nQuerung',size=32)
D.box(1030,225,210,140,'Anstieg\nLahnberge',fill='#e8f1df',size=30)
D.box(415,490,270,130,'Kernstadt\nAbstellen\n→ zu Fuß zum Ziel',fill='#fff0d9',size=24)
D.box(1010,490,230,130,'Lahnberge\nAbstellen\n→ zu Fuß zum Ziel',fill='#fff0d9',size=24)
D.arrow([(310,295),(415,295)]);D.arrow([(685,295),(740,295)]);D.arrow([(970,295),(1030,295)])
D.arrow([(550,365),(550,490)]);D.arrow([(1135,365),(1135,490)])
D.box(775,565,160,70,'Lahn',fill='#dbedf9',border='#dbedf9',size=32)
D.box(40,625,1200,85,'Lehrannahmen: feste Zielanteile, synthetischer Engpass, vereinfachter Anstieg.\nKeine maßstäbliche Karte und keine Verkehrsprognose.',fill='#ffffff',size=26)
D.save()



D=Diagram('50-prozent','Was bedeutet 50 Prozent weniger Pkw-Wege?','Bei 100 gleichbleibenden Personenwegen bedeuten 40 auf 20 Pkw-Wege eine Halbierung; der Anteil sinkt um 20 Prozentpunkte. Mehr Zufriedenheit ist gesondert zu prüfen.')
D.box(40,20,1200,80,'50 % weniger Pkw-Wege: Basis und Bezugsmenge nennen',size=36)
D.box(40,150,560,170,'Tag 1: 100 Personenwege\n40 Pkw + 60 andere\nPkw-Anteil: 40 %',size=34)
D.box(680,150,560,170,'Ziel: 100 Personenwege\n20 Pkw + 80 andere\nPkw-Anteil: 20 %',size=34)
D.arrow([(600,235),(680,235)])
D.box(40,370,1200,100,'Halb so viele Pkw-Wege: −50 % relativ, aber −20 Prozentpunkte.\nGültig für dieselbe Wegezahl und dieselbe Pkw-Besetzung.',fill='#fff0d9',size=30)
D.box(40,535,1200,150,'Und die Menschen?\nPositive und negative Erfahrungen getrennt zählen.\nWeniger Autos garantiert keine höhere Zufriedenheit.',fill='#dbedf2',size=32)
D.save()



D=Diagram('wegeketten','Abstellen ist kein Ankommen','Eine Person, ein Personenweg, mehrere Etappen. Pkw: fahren, suchen, abstellen, gehen. Bus: fahren, aussteigen, gehen. Rad: eigene Verbindung, abstellen, gehen. Ankunft erst am Gebäude.')
D.box(40,20,1200,75,'Eine Person – ein Weg – mehrere Etappen',size=36)
rows=[(130,['Pkw fahren','Nah / fern\nPlatz suchen','Abstellen','Zu Fuß\nweitergehen','Zielgebäude']),
      (270,['Bus fahren','Haltestelle','Aussteigen','Zu Fuß\nweitergehen','Zielgebäude']),
      (410,['Rad fahren\nauch eigene Wege','Abstellort','Rad abstellen','Zu Fuß\nweitergehen','Zielgebäude'])]
for y,labels in rows:
    for i,label in enumerate(labels): D.box(40+250*i,y,200,105,label,fill=('#edf3f7' if i<4 else '#e8f1df'),size=27)
    for x in [240,490,740,990]: D.arrow([(x,y+52),(x+50,y+52)])
D.box(40,560,1200,65,'Zu Fuß: schmaler Gehweg, Ampelweg oder unabhängige Verbindung.',fill='#eee2f4',size=29)
D.box(40,650,1200,55,'Modal Split zählt das Hauptverkehrsmittel – kein doppeltes Zählen der Fußetappe.',fill='#fff0d9',size=27)
D.save()

D=Diagram('lernweg','Vom reaktiven Stau zur strategischen Wahl','Vier Lernschritte: Traffic Basic, kurzer Zwei-Spuren-Vergleich, Braess und das Marburger Stufenmodell. Strategische Erwartungen im Marburger Modell sind ein Ausblick, kein implementierter Gleichgewichtslöser.')
D.box(40,20,1200,75,'MoVe 35: Erreichbarkeit, knapper Raum und individuelle Wahl',size=34)
D.box(40,150,270,160,'1 · Traffic Basic\nAbstand + Bremsen\n→ Stauwellen',size=28)
D.box(350,150,270,160,'2 · Zwei Spuren\nUngeduld\n→ Ausweichen',size=28)
D.box(660,150,270,160,'3 · Braess\nMeine Route\n→ deine Kosten',size=28)
D.box(970,150,270,160,'4 · Marburg\nWegeketten\n+ Modal Split',size=28)
for x in [310,620,930]: D.arrow([(x,230),(x+40,230)])
D.box(40,390,575,125,'Heute im Marburger Modell:\nRaum umwidmen + aus eigener\nErfahrung über Tage lernen',fill='#dbedf2',size=29)
D.box(690,390,550,125,'Als nächste Erweiterung:\nVerhalten anderer erwarten\n+ einzelne Wechsel prüfen',fill='#fff0d9',size=29)
D.arrow([(615,452),(690,452)],dash=True)
D.box(40,590,1200,90,'Gleichgewicht ≠ minimale Gesamtzeit ≠ Zufriedenheit.\nJedes Modell ergänzt eine Erklärungsebene; keines ersetzt die Fallprüfung.',size=29)
D.save()

D=Diagram('braess','Braess: zusätzliche Verbindung, schlechteres Gleichgewicht','Normiertes Lehrbeispiel mit 100 Personen: variable Kantenkosten x und y als Personenzahl, konstante Kantenkosten 120, optionale mittlere Verbindung null. Ohne Mitte je 50 Personen und Zeit 170; alle über die Mitte ergibt Zeit 200. Keine Marburger Karte.')
D.box(40,20,1200,75,'Braess: Routenwahl bei 100 Personen – ein Gedankenexperiment',size=34)
D.box(40,280,210,110,'Start',size=36)
D.box(535,130,210,110,'Oben',size=34)
D.box(535,430,210,110,'Unten',size=34)
D.box(1030,280,210,110,'Ziel',size=36)
D.arrow([(250,300),(535,185)],'Zeit = x',labelpos=(365,207))
D.arrow([(745,185),(1030,300)],'Zeit = 120',labelpos=(911,207))
D.arrow([(250,370),(535,485)],'Zeit = 120',labelpos=(360,468))
D.arrow([(745,485),(1030,370)],'Zeit = y',labelpos=(917,468))
D.arrow([(640,240),(640,430)],'Mitte: 0',dash=True,color=ORANGE,labelpos=(640,342))
D.box(40,585,1200,110,'x, y = jeweilige Personenzahl auf der Kante; Zeiten in Modelleinheiten\nOhne Mitte: 170 je Person. Alle über Mitte: 200. Einzelwechsel: 220.',fill='#fff0d9',size=29)
D.save()
print('10 editable draw.io diagrams + 10 SVG exports')
