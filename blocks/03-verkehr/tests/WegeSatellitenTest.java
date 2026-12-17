import org.nlogo.headless.HeadlessWorkspace;
import java.nio.file.Path;

/** Graph, route direction, reset and student intervention in the real NetLogo engine. */
public class WegeSatellitenTest {
  static HeadlessWorkspace model;
  static int checks;
  static Object r(String s) throws Exception { return model.report(s); }
  static void check(String expression, String message) throws Exception {
    checks++;
    if (!Boolean.TRUE.equals(r(expression))) throw new AssertionError(message + ": " + expression);
  }
  static void command(String s) throws Exception { model.command(s); }
  static void finish() throws Exception {
    for (int i=0;i<30;i++) command("go");
    check("position-im-weg = length weg - 1", "Finite arrival");
    check("count fahrende = 1", "Exactly one moving agent");
  }
  public static void main(String[] args) throws Exception {
    model=HeadlessWorkspace.newInstance();
    try {
      model.open(Path.of(args[0]).toAbsolutePath().toString());
      command("setup");
      check("count orte = 11 and count strassen = 14", "Small baseline graph");
      check("weg = [\"von-nord\" \"abfahrt-a\" \"quartier-nord\" \"ziel\"]", "Outbound uses the permitted exit");
      check("position-im-weg = 0 and not any? strassen with [hin-benutzt? or rueck-benutzt?]", "Start is untraveled");
      command("go");
      check("position-im-weg = 1 and count strassen with [hin-benutzt?] = 1", "One click traverses one directed edge");
      finish();
      check("all? fahrende [distance (ort-mit \"ziel\") = 0]", "Correct outbound endpoint");
      command("rueckweg");
      check("count strassen with [hin-benutzt?] = 3", "Outbound trace retained for comparison");
      check("weg = [\"ziel\" \"quartier-sued\" \"auffahrt-a\" \"nach-nord\"]", "Return uses northbound entry, not reversed exit");
      finish();
      check("all? fahrende [distance (ort-mit \"nach-nord\") = 0]", "Correct return endpoint");
      check("empty? finde-weg \"nach-nord\" \"ziel\"", "No invented motorway U-turn");
      check("not empty? finde-weg \"von-sued\" \"ziel\"", "Opposite approach exists");
      check("not empty? finde-weg \"ziel\" \"nach-sued\"", "Opposite departure exists");
      command("setup teststrasse \"quartier-nord\" \"nach-nord\" \"Zusätzliche Test-Auffahrt\" rueckweg");
      check("weg = [\"ziel\" \"quartier-nord\" \"nach-nord\"]", "A changed assumption changes the computed route");
      check("count strassen with [testverbindung?] = 1", "Counterfactual marked explicitly");
      finish();
      command("hinweg");
      check("count strassen = 14 and not any? strassen with [testverbindung?]", "Reset restores coded baseline");
      command("ask strassen with [[kennung] of end1 = \"quartier-sued\" and [kennung] of end2 = \"auffahrt-a\"] [die] rueckweg go");
      check("empty? weg and not any? fahrende", "Disconnected route handled without teleportation");
      command("setup");
      check("count fahrende = 1 and count texte = 20", "Repeated setup remains clean");
      System.out.println("PASS " + checks + " checks; directed routes, one agent, counterfactual and resets.");
    } finally { model.dispose(); }
    System.exit(0);
  }
}
