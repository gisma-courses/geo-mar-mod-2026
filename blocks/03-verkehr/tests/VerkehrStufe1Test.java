import org.nlogo.headless.HeadlessWorkspace;
import java.util.Arrays;

/** Checks real NetLogo state: people, occupied cells, reserved lane and destination storage. */
public class VerkehrStufe1Test {
  static HeadlessWorkspace model;
  static int checks;
  static double n(String expression) throws Exception {return ((Number)model.report(expression)).doubleValue();}
  static void check(boolean ok,String message) {checks++; if(!ok) throw new AssertionError(message);}
  static double[] run(int people,int bus,int bike,int inflow,int parking,boolean measure) throws Exception {
    model.command("set anzahl-personen "+people+" set bus-anteil "+bus+" set rad-anteil "+bike+
      " set personen-pro-tick "+inflow+" set bus-takt 15 set stellplaetze "+parking+" set bus-vorrang? "+measure+" set lernen? false setup");
    int t=0;boolean parkingBackpressure=false;
    while(!Boolean.TRUE.equals(model.report("fertig?")) && t++<6000) {
      model.command("go");
      check(Boolean.TRUE.equals(model.report("bilanz-ok?")),"Passenger balance at "+t);
      check(Boolean.TRUE.equals(model.report("raum-ok?")),"Space, reserved lane and crossing at "+t);
      if(Boolean.TRUE.equals(model.report("parkend \"pkw\" = plan-parken and any? fahrzeuge with [phase = \"strasse\" and verkehrsmittel = \"pkw\" and position-laengs = ziel-laenge]"))) parkingBackpressure=true;
    }
    check(t<6000,"All finite trips complete");
    check(n("count reisende")==people,"No regenerated demand");
    check(n("angekommen \"bus\"")==Math.floor(people*bus/100.0+0.5),"Bus demand fixed");
    check(n("angekommen \"rad\"")==Math.floor(people*bike/100.0+0.5),"Bicycle demand fixed");
    check(n("count fussgaenger with [zustand = \"angekommen\"]")==24,"All pedestrians cross");
    check(n("count fahrzeuge with [phase != \"geparkt\"]")==0,"Only stored vehicles remain");
    check(n("count reisende with [ankunft-tick < start-tick]")==0,"Valid travel times");
    if(parking==5 && bus==0 && bike==0 && people>=40) check(parkingBackpressure,"Full parking must block the roadway");
    check(n("count reisende with [ankunft-tick - start-tick < referenz-zeit]")==0,"Real trip no faster than matched free reference");
    double[] result={n("ticks"),n("reisezeit \"pkw\""),n("reisezeit \"bus\""),n("reisezeit \"rad\""),n("fuss-wartezeit"),n("max-vor-netz")};
    model.command("go");check(n("ticks")==result[0],"Completed run stops");
    return result;
  }
  public static void main(String[] args) throws Exception {
    model=HeadlessWorkspace.newInstance();
    try {
      model.open(args[0]);
      double[] a=run(120,40,10,3,20,false);
      double[] b=run(120,40,10,3,20,true);
      check(!Arrays.equals(a,b),"Visible lane measure must change the trajectory");
      check(Arrays.equals(a,run(120,40,10,3,20,false)),"Deterministic reproducibility");
      check(n("length vergleich-a") > 0,"A result survives Setup");
      run(40,0,0,3,5,false);run(40,0,0,3,5,true);
      run(60,0,100,3,20,true);run(60,100,0,3,20,true);
      run(20,40,10,1,20,false);
      model.command("set bus-vorrang? false setup go set bus-vorrang? true set stellplaetze 60");
      check(Boolean.FALSE.equals(model.report("plan-vorrang?")),"Measure frozen until Setup");
      check(n("plan-parken")==20,"Parking input frozen until Setup");
      model.command("set anzahl-personen 40 set bus-anteil 40 set rad-anteil 10 set personen-pro-tick 3 set stellplaetze 10 set lernen? true setup");
      double base=n("basis-pkw");
      for(int day=1;day<=5;day++) {
        model.command("while [not fertig?] [go]");
        check(n("tag")==day,"Visible day count");
        check(n("count reisende with [tages-gefuehl != 0]")==40,"Every person has a positive or negative experience");
        check(n("length tagebuch")==day,"Daily modal split and emotions recorded");
        check(n("basis-pkw")==base,"50 percent baseline must not drift");
        check(n("count reisende with [person-id < 0 or person-id >= 40]")==0,"Persistent individual identity");
        if(day<5)model.command("neuer-tag");
      }
      check(n("count reisende with [affekt-pkw != 0 or affekt-bus != 0 or affekt-rad != 0]")>0,"Emotional memory updated");
      System.out.println("Learning history: "+model.report("tagebuch"));
      System.out.println("PASS "+checks+" checks; [ticks, car, bus, bike, foot wait, peak outside vehicles]");
      System.out.println("A "+Arrays.toString(a));System.out.println("B "+Arrays.toString(b));
    } finally {model.dispose();}
    System.exit(0);
  }
}
