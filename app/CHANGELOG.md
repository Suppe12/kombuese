# Kombüse – Versionen

Neueste oben. Die App zeigt die Version unten an, Antippen öffnet diese Liste.

## 2.3.0 – 2027-01-01
- Sicherheit: Alle Pakete erneuert, mit allen bisher veröffentlichten Sicherheitskorrekturen, nicht nur den schweren: Python 3.15, SQLite 3.55, Anthropic-Paket 2.25, yt-dlp 2026.12.12 und die neuesten Korrekturen von Alpine
- Sicherheit: Die Kombüse bringt jetzt ein eigenes, kleines ffmpeg mit, das nur kann, was der Videoimport braucht, und kein pip mehr. Damit fällt ein großer Teil der Pakete weg, und das Image ist kleiner
- Sicherheit: Ein Backup, dessen Datenbank mehr enthält als einfache Tabellen, wird abgelehnt
- yt-dlp aktualisiert sich jetzt ohne pip und prüft den Download
- Englisch: Mengen im Vorrat und auf der Einkaufsliste stehen in der Mehrzahl („2 cans“ statt „2 can“)
- Videos: Eine Adresse, in der „404“ vorkommt, wurde manchmal als gelöschtes Video gemeldet
- Videos: Nach einem Update der Kombüse gilt wieder die neuere yt-dlp-Version. Bisher blieb eine früher selbst aktualisierte Kopie aktiv, auch wenn sie älter war
- Rezepte: Fett markierter Text wird jetzt auch in der App fett angezeigt, beim Kochen, in Notizen und im Mealprep. Bisher standen dort die Sternchen
- Rezepte: Ein Tipp auf „Original“ neben den Portionen stellt die Menge des Originalrezepts ein. Was nur als ganzes Rezept zubereitet wird, etwa Brot oder Kuchen, öffnet gleich so, und + und − zählen ganze Brote (1×, 2×, 3×). Rezepte mit mehr als 20 Portionen lassen sich jetzt auch ganz zubereiten

## 2.2.1 – 2026-12-30
- Sicherheit: Ein präparierter Link auf die Anmeldeseite konnte nach dem Anmelden auf eine fremde Seite führen. Jetzt geht es immer in die eigene Kombüse
- Eine sehr lange Zutatenzeile mit Zeilenumbruch konnte den Server ausbremsen

## 2.2.0 – 2026-12-30
- Neu: Gefrierschrank, Wochenplan und Essen gehören jetzt zusammen. Tippe im Vorrat auf etwas Eingefrorenes und trag es gleich als gegessen ein (auch in Yazio) oder leg es auf einen Tag. Eingeplante Portionen sind reserviert, der Vorrat zeigt „2 eingeplant“
- Neu: Die Woche lässt sich von Hand planen. Jeder Tag hat ein **＋**, zur Auswahl stehen deine Rezepte und was im Gefrierschrank liegt
- Planst du ein Gericht ein, das schon eingefroren ist, fragt die Kombüse, ob es aus dem Gefrierschrank kommt oder frisch gekocht wird. Einträge im Plan lassen sich auch später noch verknüpfen
- Der KI-Wochenplan reserviert, was er aus dem Gefrierschrank einplant, und nimmt nie mehr, als frei ist
- Neu: **Was essen wir heute?** Ist für heute nichts geplant, zeigt die Startseite auf Tippen drei Vorschläge: etwas aus dem Gefrierschrank, ein Gericht, für das das meiste da ist, und einen schnellen Liebling. Sofort und ohne KI
- Neu: **Auftau-Erinnerung.** Ist für morgen etwas aus dem Gefrierschrank geplant, kommt um 19 Uhr eine Nachricht. Uhrzeit und Schalter stehen unter ⚙️ → Benachrichtigungen
- Neu: **Haltbarkeit im Vorrat.** Zu allem im Schrank kannst du das MHD eintragen, auch gleich beim Scannen. Es reicht, „0327“ für Ende März 2027 zu tippen. Mehrere Packungen haben ihr eigenes Datum, die älteste wird zuerst verbraucht
- Die Startseite zeigt, was abgelaufen ist und was diesen Monat oder bald abläuft, aus Schrank, Gefrierschrank und Blöcken. 14 Tage vorher kommt eine Nachricht. Vorlauf, Uhrzeit und Schalter stehen unter ⚙️ → Benachrichtigungen
- Neu: **🪦 Lebensmittelfriedhof.** Was du wegwirfst, bekommt einen Grabstein, aus Schrank, Gefrierschrank und Blöcken und auch gleich beim Scannen. Dazu steht, wie viel es dieses Jahr war, was am häufigsten dort landet und was am längsten vergessen wurde. Der Friedhof steht unten im Vorrat, sobald dort etwas liegt, und Versehentliches lässt sich zurückholen
- Neu: **Kühlschrank im Vorrat.** Was zuerst weg muss, steht oben, und ein Tipp auf „leer“ nimmt es raus. Steht kein Datum drauf, schätzt die Kombüse, wie lange es hält (mit „ca.“), und meldet sich 2 Tage vorher
- Neu: **Nachträglich einfrieren.** Schaffst du das Hackfleisch nicht rechtzeitig, frierst du es ganz oder zum Teil ein, und die Haltbarkeit passt sich an. Auftauen geht genauso
- Gekaufte Tiefkühlware und Eingefrorenes stehen jetzt auch im Gefrierschrank, unter „Zutaten“. Der Barcode-Scanner ist an allen drei Orten dabei und schlägt den Platz gleich vor
- Die Einkaufsliste rechnet ab, was in Kühlschrank, Schrank und Gefrierschrank liegt. Abgelaufenes zählt nicht mehr mit
- Neu: **Einkauf fertig.** Ein Tipp, und alles Abgehakte steht vorsortiert nach Kühlschrank, Schrank und Gefrierschrank da. Kurz korrigieren, bestätigen, die Liste ist leer. Mit „Zurück“ ist alles wieder wie vorher
- Neu: **🧾 Kassenzettel.** Foto machen, die KI liest ihn und füllt dieselbe Ansicht. Was sie nicht sicher erkennt, fragt sie und merkt es sich für den nächsten Einkauf. Preise bleiben außen vor, das Foto wird danach gelöscht
- Mit Bring wartet Frisches nach dem Einkauf auf der Startseite aufs Einräumen. Haltbares landet weiter von selbst im Schrank
- Neu: **Vorrat durchsehen.** Alle 7 Tage für den Kühlschrank und alle 90 Tage für Schrank und Gefrierschrank fragt die Startseite, ob noch alles da ist. Die Abstände stehen unter ⚙️ → Benachrichtigungen
- „Was koche ich?“ nimmt jetzt zuerst, was im Kühlschrank liegt oder bald abläuft
- Nach diesem Update zeigt eine kurze Tour einmal pro Konto, was neu ist. Du findest sie danach unter ⚙️ → Über
- „Rückgängig“ nach dem Essen legt die Portion zurück in den Gefrierschrank, bisher war sie weg
- Blöcke: Der Hinweis „Passt für deine Blöcke“ fehlte auf einem neuen Gerät auf der ersten Karte

## 2.1.0 – 2026-12-25
- Neu: Beim Entdecken gibt es unter „Nachschub holen“ die Auswahl **🧱 Für Blöcke** (wenn du Blöcke eingeschaltet hast). Passende Karten sind markiert, und nach einem Like steht das Rezept gleich fertig im Bereich Blöcke. Auch Rezepte aus Links und Fotos ordnet die KI jetzt beim Anlegen ein, sobald du Formen eingetragen hast
- Blöcke: Die KI ist strenger. Es zählen nur noch Gerichte mit Soße und kleinen Stücken, keine Aufläufe, Filets, One-Pots oder zerlegten Gerichte
- Blöcke mit KI „Extern“: Der Lauf endete als fehlgeschlagen, obwohl alles gespeichert war
- Blöcke: Nach „KI nachschauen lassen“ meldete die App fälschlich „Aufwärm-Tipps angefragt“

## 2.0.0 – 2026-12-25
- Neu: ein **＋** in der Mitte der Leiste. Von dort trägst du alles ein: Rezept, Einkaufsliste, Gericht für die Woche, Mealprep, Gefrierschrank, Schrank oder Kochbuch
- Neu: Jeder stellt sich seine Leiste selbst zusammen (⚙️ → „Leiste und Startseite“). Was nicht in der Leiste steht, liegt als Kachel auf der Startseite, Entdecken und Vorrat lassen sich auch ganz ausblenden. Bestehende Konten behalten ihre Leiste, neue starten mit Start, Rezepte, Woche und Einkauf
- Neu: **Blöcke** für alle, die Saucen und Beilagen in Silikonformen einfrieren (aus, einschalten unter ⚙️ → „Leiste und Startseite“). Du trägst deine Formen ein und wählst, wie groß ein Essen sein soll. Die Kombüse rechnet das Rezept passend um, stimmt es auf ganze Packungen ab und führt dich im Kochmodus bis zum Einfrieren. Später stellst du dir aus den Blöcken ein Essen zusammen, mit Nährwerten. Welche Rezepte sich eignen, schätzt auf Wunsch die KI einmal ein, oder du trägst es selbst ein
- Neu: Kochst du mehr oder weniger Portionen, stehen auch in den Schritten und im Kochmodus die passenden Mengen
- Neu: Nachricht des Betreibers (⚙️ → Haushalte, nur mit mehreren Haushalten): Sie steht bei allen auf der Startseite, bis man sie schließt
- Nach diesem Update zeigt eine kurze Tour einmal pro Konto, was neu ist. Du findest sie danach unter ⚙️ → Über
- Übersetzungen: Meldungen vom Server, Hinweise der KI-Läufe und Notizen in Rezepten kommen jetzt in der Sprache der App. Vorher standen viele davon in der englischen App auf Deutsch. Für API-Tokens gilt die Sprache des Haushalts, eigene Skripte sollten also auf den Statuscode achten und nicht auf den Text

## 1.6.1 – 2026-12-24
- Mealprep-Ablauf: Läuft die KI in der App (Claude oder OpenAI-kompatibel), konnte sie den fertigen Ablauf nicht speichern („403 nicht erlaubt“), und jeder Lauf endete als fehlgeschlagen. Die Sperre für Kontoseiten traf versehentlich auch den Mealprep-Modus

## 1.6.0 – 2026-12-22
- Neu: Mit Claude als KI kann die Websuche über ein eigenes SearXNG laufen statt über Anthropics Suche (⚙️ → KI, „Eigene Websuche“). Das spart 0,01 $ pro Suche, ein Nachschub braucht oft 15–20 Suchen. Seiten liest weiter Anthropic. Jedes Mitglied kann sie für seinen Haushalt wieder ausschalten, auch wenn der Betreiber die KI verwaltet
- Englische App: Der Hinweis beim Tauschen auf ein Rezept, das nur ganz gemacht wird, und die Vorratsnotiz zum Rest kamen auf Deutsch
- Neu: Rezept-Pool für Installationen mit mehreren Haushalten (⚙️ → Haushalte, nur der Betreiber schaltet ihn an). Beim Nachschub schaut die KI zuerst, welche Rezepte aus dem Netz anderen Haushalten gefallen haben und zum eigenen Geschmack passen, und sucht nur den Rest im Netz. Solche Karten zeigen „❤️ Hat 2 anderen Haushalten gefallen“, ein Like macht daraus das Rezept ohne KI-Lauf. Geteilt wird nur, was auf der Karte steht, nie Namen, eigene Rezepte, Notizen oder Sterne. Was mehr Haushalten nicht gefallen hat, als es mochten, wird nicht mehr angeboten. Jedes Mitglied kann den Pool für seinen Haushalt ausschalten (⚙️ → Rezept-Pool und Websuche), dann gibt es keine Pool-Karten mehr und die eigenen Karten zählen für niemanden

## 1.5.0 – 2026-12-19
- Sicherheit (Pentest 2026-12-12, Details in `docs/security.md`): Admins eines weiteren Haushalts können für ntfy, Whisper und die KI keine Adressen im lokalen Netz mehr eintragen, das darf nur der Betreiber (Haushalt 1). Bereits gespeicherte lokale Adressen anderer Haushalte werden nicht mehr abgerufen
- Sicherheit: Ein API-Token in der Adresse (`?token=`) gilt nur noch für den Kalender-Feed, yt-dlp aktualisieren dürfen nur Instanz-Admins
- Neu: „Nur als ganzes Rezept zubereiten“ unter „Rezept bearbeiten“, gedacht für Backwerk wie Bananenbrot, Muffins oder Kekse. Wochenplan, Planeinträge und Einkaufsliste nehmen dann immer ganze Formen oder Bleche statt z. B. einer Viertel-Form, der Rest kommt als Vorrat dazu. Die KI setzt das beim Import von Backwerk selbst
- Wochenplan tauschen: Es zählen jetzt die Mahlzeiten, die das alte Gericht abgedeckt hat, nicht seine Rezept-Portionen. Die KI muss alle Texte zum alten Gericht neu schreiben (Kochtag, Reste, Mealprep-Tag, Ablauf, Zusammenfassung), sonst lehnt die App den Vorschlag ab
- KI-Kosten: Claude Haiku 5.5 wird bei Anfragen mit mehr als 100.000 Tokens Prompt teurer abgerechnet. Lehnt ein Modell eine Anfrage ab und ein anderes springt ein, zählen jetzt beide Versuche zum jeweiligen Preis. Das Laufprotokoll rechnet damit jede Anfrage so wie Anthropic; vorher lag es etwa 9 % unter der Console, und die Tageslimits griffen zu spät
- Kochbuch als PDF: Das Fenster zeigt wieder einen ganzen Satz („Das Kochbuch wird erstellt …“) statt „… dauert es etwas. wird erstellt …“
- Eine Portionszahl wie „nan“ konnte die Rezeptliste eines Haushalts lahmlegen; falsche Eingaben an die API ergeben jetzt eine klare Fehlermeldung (400) statt eines Serverfehlers

## 1.4.2 – 2026-12-12
- Gemerkt: Nach „Doch nicht“ (✕) lässt sich die Karte 8 Sekunden lang mit „↶ Zurück“ wiederholen, samt Stern. Bisher war sie bei einem Fehltipp neben dem ★ einfach weg

## 1.4.1 – 2026-12-12
- Neu: Rezepte löschen. Unten in „Rezept bearbeiten“ → „Rezept löschen“, mit Rückfrage. Bild, Platz im Kochbuch und Freigabelink verschwinden mit, im Wochenplan bleibt der Name als einfacher Eintrag stehen, und die KI schlägt das Gericht nicht noch einmal vor
- Push-Benachrichtigungen aufs iPhone gehen wieder, wenn die Kombüse nur unter einer internen Adresse (z. B. `https://kombuese.internal`) läuft: Apple lehnte den Absender-Kontakt mit „BadJwtToken“ ab. Als Kontakt nimmt die App jetzt nur öffentliche Adressen, sonst die Projektseite

## 1.4.0 – 2026-12-12
- Neu: Zutat tauschen. Im Rezept und im Kochmodus über ⇄ an der Zutat, z. B. Rinderhack gegen das Light-Hack von Lidl: Werte je 100 g per Suche oder Barcode aus Open Food Facts oder selbst eingetragen. Die Nährwerte je Portion werden neu gerechnet, und der Tausch zählt für dieses Mal, wenn du das Gericht als gegessen einträgst (auch in Yazio)
- Einstellungen → KI: Bei „Extern“ und „Aus“ erscheinen die Felder für Modell und Schlüssel nicht mehr
- Neu: Rezept zum Gericht. Unter „+ Neu“ → „Gericht fotografiert“ ein Foto vom Essen machen, wie es serviert wurde (Restaurant, bei Freunden): Die KI erkennt das Gericht, sucht im Netz das passende Rezept, legt es mit deinem Foto als Rezeptbild an und schreibt dazu, was sie erkannt, angepasst und geschätzt hat
- Mehrere Haushalte: Instanz-Admins richten unter ⚙️ → Haushalte → 🤖 die KI jedes Haushalts ein (Anbieter, Modell, Schlüssel, Kostengrenzen) und sehen seine Läufe. Mit „Vom Betreiber verwaltet“ können die Admins des Haushalts sie nicht mehr ändern. Die Haushaltsliste zeigt, welche KI jeder nutzt
- API-Token mit dem Bereich „Nur Status lesen“: darf nur `GET /api/status`, z. B. für eine Dashboard-Kachel
- KI-Läufe: Websuche und Seitenabruf stehen jetzt im Laufprotokoll, Fehler mit Code. Nach einem Fehler versucht die KI es erneut, statt den Nachschub gleich aufzugeben (in einem neuen, leeren Haushalt brach er so einmal mit 0 Karten ab)

## 1.3.4 – 2026-12-12
- Englisch: Hinweise auf der Einkaufsliste wie „needed 3 cans, 1 can in cupboard; drained“ sind jetzt ganz übersetzt (vorher blieb „im Schrank“ stehen, wenn das Rezept noch eine Notiz zur Zutat hatte)

## 1.3.3 – 2026-12-08
- Mehr Abwechslung im Stapel: Ein Nachschub bringt jede Gerichtsart höchstens einmal (nicht mehr 4× Rührei oder 2× Eintopf), auch beim Frühstück. Die KI bekommt beim Anlegen einer Karte einen Hinweis, wenn gerade eine ähnliche dazukam
- Englisch: Die Standard-Tags eines Rezepts (Vegetarisch, Schnell, Mealprep …) erscheinen in der Rezeptansicht und im PDF übersetzt, wie schon in den Filtern

## 1.3.2 – 2026-12-07
- Gelikte Gerichte werden gleich nach „Nachschub holen“ zu Rezepten, sonst schon nach 5 statt 10 Minuten ohne Swipen
- Viele Likes auf einmal (z. B. 37) gehen in einem Import-Lauf ganz durch: er holt sie in Zehnerpaketen, statt dass eine lange Liste abgeschnitten wird und ein paar bis zum nächsten Lauf liegen bleiben. `GET /api/likes` kennt dafür `?limit=`
- Reicht das restliche KI-Tageslimit für eine Aktion voraussichtlich nicht (geschätzt aus den letzten Läufen derselben Art), wartet sie bis Mitternacht, statt mittendrin abzubrechen. Die Startseite zeigt dann einen kurzen Hinweis, was wartet

## 1.3.1 – 2026-12-07
- PDF am Computer: „Herunterladen“ speichert die Datei direkt (statt das Teilen-Fenster von Windows zu öffnen), „Ansehen“ öffnet sie auf derselben Adresse, also ohne erneute Anmeldung
- PDF in der Homescreen-App: „Ansehen“ öffnet das PDF über einen Link, der 30 Minuten gilt und keine Anmeldung braucht
- Nach der Anmeldung geht es zur Seite, die man öffnen wollte (z. B. einem PDF), statt zur Startseite

## 1.3.0 – 2026-12-07
- Kochbücher: Rezepte in eigenen Kochbüchern sammeln (ein Rezept kann in mehreren stecken), unter Rezepte → 📚 Kochbücher. Jedes Kochbuch als PDF mit Deckblatt (Foto-Collage und Titel), Inhaltsverzeichnis mit Seitenzahlen, allen Rezepten und gestalteter Rückseite. Der ganze Haushalt sieht alle Kochbücher, ändern dürfen wer es angelegt hat und Admins
- Lange Links in Rezeptnotizen (z. B. Bildnachweise) brechen am Handy um, statt die Seite seitlich verschiebbar zu machen

## 1.2.0 – 2026-12-06
- Timer im Koch- und Mealprep-Modus laufen weiter, wenn man die App verlässt und zurückkommt; abgelaufene Timer melden sich dann
- Startseite: Wie viel vom KI-Tageslimit heute verbraucht ist, in Prozent (sichtbar, wenn die KI in der App läuft und ein Tageslimit gesetzt ist)

## 1.1.0 – 2026-12-05
- Kurze Tour durch die App bei der ersten Anmeldung eines Kontos: zeigt Start, Entdecken, Gemerkt, Rezepte, Woche, Einkauf, Vorrat und Einstellungen. Überspringbar, unter ⚙️ → Über jederzeit wieder startbar, gilt je Konto auf allen Geräten

## 1.0.1 – 2026-12-01
- Lange Meldungen brechen am Handy um, statt links und rechts abgeschnitten zu werden

## 1.0.0 – 2026-11-27
- Erste öffentliche Version
