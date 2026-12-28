//#claude  Sprachen der App. Der deutsche Text ist der Schluessel, darunter en, fr, es, it. {0}, {1} = eingesetzte Werte
import Foundation

enum Lang {
    static let all = [("de", "Deutsch"), ("en", "English"), ("fr", "Français"), ("es", "Español"), ("it", "Italiano")]
    static var choice = ""            // leer = wie der Mac
    static var missing: Set<String> = []
    static var current: String {
        if all.contains(where: { $0.0 == choice }) { return choice }
        for l in Locale.preferredLanguages { let k = String(l.prefix(2)); if all.contains(where: { $0.0 == k }) { return k } }
        return "en"
    }
    static var locale: Locale { Locale(identifier: ["de": "de_DE", "fr": "fr_FR", "es": "es_ES", "it": "it_IT"][current] ?? "en_GB") }
    static var dayFormat: String { current == "de" ? "EEE d.M." : current == "en" ? "EEE d MMM" : "EEE d/M" }
    /// Bloecke aus fuenf Zeilen: de, en, fr, es, it
    static let blocks: [[String]] = [table, textsLamps, textsShare].filter { !$0.isEmpty }.joined(separator: "\n\n").components(separatedBy: "\n\n").map { $0.split(separator: "\n").map { $0.replacingOccurrences(of: "\\n", with: "\n") } }
    static let map: [String: [String]] = Dictionary(blocks.filter { $0.count == 5 }.map { ($0[0], $0) }, uniquingKeysWith: { a, _ in a })
}
func tr(_ de: String, _ values: Any...) -> String {
    let i = Lang.all.firstIndex { $0.0 == Lang.current }!
    var s = de
    if let row = Lang.map[de] { s = row[i] } else if !de.isEmpty { Lang.missing.insert(de) }
    for (n, v) in values.enumerated() { s = s.replacingOccurrences(of: "{\(n)}", with: "\(v)") }
    // geschuetzte Leerzeichen: vor % und …, im Franzoesischen auch vor : ? ! und innen an « »
    for t in [" %", " …"] + (Lang.current == "fr" ? [" :", " ?", " !", " »"] : []) { s = s.replacingOccurrences(of: t, with: "\u{A0}" + t.dropFirst()) }
    return Lang.current == "fr" ? s.replacingOccurrences(of: "« ", with: "«\u{A0}") : s
}

private let table = #"""
Vorschau der Lampe
Preview of the light
Aperçu de la lampe
Vista previa de la luz
Anteprima della luce

Modus {0}
Mode {0}
Mode {0}
Modo {0}
Modalità {0}

Vorlage
Preset
Modèle
Plantilla
Modello

Takt
Timing
Rythme
Ritmo
Ritmo

Alle so schnell wie „{0}“
Same speed for all as “{0}”
Tous à la vitesse de « {0} »
Todos tan rápido como «{0}»
Tutti alla velocità di «{0}»

Reihum blinken
Blink in turn
Clignoter à tour de rôle
Parpadear por turnos
Lampeggiare a turno

Alle gleichzeitig
All at once
Tous en même temps
Todos a la vez
Tutti insieme

Löschen
Delete
Supprimer
Eliminar
Elimina

Sofort auf der Lampe zeigen
Show on the light right away
Afficher tout de suite sur la lampe
Mostrar enseguida en la luz
Mostra subito sulla luce

Die Lampe begrenzt das Licht ähnlich wie die Original-Firmware. Hier leuchtet höchstens: {0}.
The light limits brightness much like the original firmware. Maximum here: {0}.
La lampe limite la luminosité à peu près comme le firmware d’origine. Maximum ici : {0}.
La luz limita el brillo de forma parecida al firmware original. Máximo aquí: {0}.
La luce limita la luminosità in modo simile al firmware originale. Massimo qui: {0}.

Auf der Straße dürfen Vorder- und Rücklicht in Deutschland nicht blinken (§ 67 StVZO).
On German roads, front and rear lights must not flash (§ 67 StVZO). Check the rules in your country.
En Allemagne, les feux avant et arrière ne doivent pas clignoter sur la route (§ 67 StVZO). Vérifie les règles de ton pays.
En Alemania, las luces delantera y trasera no pueden parpadear en la vía pública (§ 67 StVZO). Consulta las normas de tu país.
In Germania le luci anteriore e posteriore non possono lampeggiare su strada (§ 67 StVZO). Controlla le regole del tuo Paese.

Helligkeit {0}
Brightness {0}
Luminosité {0}
Brillo {0}
Luminosità {0}

Effekt {0}
Effect {0}
Effet {0}
Efecto {0}
Effetto {0}

Tempo
Speed
Vitesse
Velocidad
Velocità

Tempo {0}
Speed {0}
Vitesse {0}
Velocidad {0}
Velocità {0}

Versatz
Offset
Décalage
Desfase
Sfasamento

Versatz {0}
Offset {0}
Décalage {0}
Desfase {0}
Sfasamento {0}

Weiß vorne
White front
Blanc avant
Blanco delante
Bianco davanti

Rot rechts
Red right
Rouge droit
Rojo derecha
Rosso destro

Rot links
Red left
Rouge gauche
Rojo izquierda
Rosso sinistro

Roter Ring
Red ring
Anneau rouge
Anillo rojo
Anello rosso

Gelber Ring
Yellow ring
Anneau jaune
Anillo amarillo
Anello giallo

dauernd an
steady
fixe
fija
fissa

blinken
blink
clignotement
parpadeo
lampeggio

hell und schwach
bright and dim
fort et faible
fuerte y tenue
forte e debole

kurz blitzen
short flash
éclair court
destello corto
lampo breve

Doppelblitz
double flash
double éclair
destello doble
doppio lampo

pulsieren
pulse
pulsation
pulso
pulsazione

Dreifachblitz
triple flash
triple éclair
destello triple
triplo lampo

Dauerlicht + Blitz
steady + flash
fixe + éclair
fija + destello
fissa + lampo

Dauerlicht + Doppelblitz
steady + double flash
fixe + double éclair
fija + destello doble
fissa + doppio lampo

atmen
breathing
respiration
respiración
respiro

ausklingen
fade out
fondu
desvanecimiento
dissolvenza

aus
off
éteinte
apagada
spenta

Nach Studien
Based on studies
D’après des études
Según estudios
Secondo gli studi

Hinten: hell und schwach, 1 s
Rear: bright and dim, 1 s
Arrière : fort et faible, 1 s
Detrás: fuerte y tenue, 1 s
Dietro: forte e debole, 1 s

Vorne: hell und schwach, 1 s
Front: bright and dim, 1 s
Avant : fort et faible, 1 s
Delante: fuerte y tenue, 1 s
Davanti: forte e debole, 1 s

Dauerlicht
Steady light
Lumière fixe
Luz fija
Luce fissa

Hinten
Rear
Arrière
Detrás
Dietro

Vorne
Front
Avant
Delante
Davanti

Weiß und roter Ring
White and red ring
Blanc et anneau rouge
Blanco y anillo rojo
Bianco e anello rosso

Weitere Muster
More patterns
Autres motifs
Más patrones
Altri motivi

Rot im Wechsel
Alternating red
Rouge alterné
Rojo alterno
Rosso alternato

Rotes Lauflicht
Red chaser
Chenillard rouge
Rojo en secuencia
Rosso in sequenza

Dauerlicht mit Doppelblitz
Steady with double flash
Fixe avec double éclair
Fija con destello doble
Fissa con doppio lampo

Rot atmen
Breathing red
Respiration rouge
Respiración roja
Respiro rosso

Gelb blinken
Blinking yellow
Jaune clignotant
Amarillo intermitente
Giallo lampeggiante

Ringe im Wechsel
Alternating rings
Anneaux alternés
Anillos alternos
Anelli alternati

Weiß blitzen
White flash
Éclair blanc
Destello blanco
Lampo bianco

Allgemein
General
Général
General
Generale

Automatisch einschalten durch
Turn on automatically with
Allumage automatique par
Encender automáticamente con
Accensione automatica con

iPhone-Mitteilung „Firefly an“
iPhone notification “Firefly an”
Notification iPhone « Firefly an »
Notificación del iPhone «Firefly an»
Notifica dell’iPhone «Firefly an»

Rad-Training auf der Apple Watch
Cycling workout on the Apple Watch
Exercice de vélo sur l’Apple Watch
Entreno de ciclismo en el Apple Watch
Allenamento in bici su Apple Watch

So wie bisher. Dein iPhone bleibt mit der Lampe gekoppelt.
The light reacts to notifications with the text “Firefly an” (on) and “Firefly aus” (off). Your iPhone stays paired with it.
La lampe réagit aux notifications « Firefly an » (allumer) et « Firefly aus » (éteindre). Ton iPhone reste jumelé.
La luz reacciona a las notificaciones «Firefly an» (encender) y «Firefly aus» (apagar). Tu iPhone sigue enlazado.
La luce reagisce alle notifiche «Firefly an» (accendi) e «Firefly aus» (spegni). Il tuo iPhone resta abbinato.

Die Lampe meldet sich bei der Uhr als Trittfrequenz-Sensor. Startest du ein Rad-Training, geht das Licht an. Die Mitteilungen vom iPhone gehen solange nicht.\n\nNur beim ersten Mal: speichern, auf „Fertig“ klicken, dann auf der Uhr: Einstellungen → Bluetooth → Firefly.
To the watch, the light looks like a cadence sensor. Start a cycling workout and the light turns on. iPhone notifications do not work with this setting.\n\nFirst time only: save, click “Done”, then on the watch: Settings → Bluetooth → Firefly.
Pour la montre, la lampe est un capteur de cadence. Quand tu démarres un exercice de vélo, elle s’allume. Les notifications de l’iPhone ne marchent pas avec ce réglage.\n\nLa première fois seulement : enregistre, clique sur « Terminé », puis sur la montre : Réglages → Bluetooth → Firefly.
Para el reloj, la luz es un sensor de cadencia. Al empezar un entreno de ciclismo, se enciende. Con este ajuste no funcionan las notificaciones del iPhone.\n\nSolo la primera vez: guarda, haz clic en «Listo» y luego en el reloj: Ajustes → Bluetooth → Firefly.
Per l’orologio la luce è un sensore di cadenza. Quando avvii un allenamento in bici, si accende. Con questa impostazione le notifiche dell’iPhone non funzionano.\n\nSolo la prima volta: salva, fai clic su «Fine», poi sull’orologio: Impostazioni → Bluetooth → Firefly.

Dann startet
Then start
Démarrer ensuite
Entonces se inicia
Poi parte

Licht automatisch aus
Turn off automatically
Extinction automatique
Apagado automático
Spegnimento automatico

nie
never
jamais
nunca
mai

nach {0} Minuten
after {0} minutes
après {0} minutes
tras {0} minutos
dopo {0} minuti

Auf das iPhone hören
Listen to the iPhone
Écouter l’iPhone
Escuchar al iPhone
Ascolta l’iPhone

Auf die Apple Watch hören
Listen to the Apple Watch
Écouter l’Apple Watch
Escuchar al Apple Watch
Ascolta l’Apple Watch

immer
always
toujours
siempre
sempre

zu festen Zeiten
at set times
à heures fixes
a horas fijas
a orari fissi

nach meinem Kalender
from my calendar
selon mon calendrier
según mi calendario
secondo il mio calendario

Mo
Mo
Lu
Lu
Lu

Di
Tu
Ma
Ma
Ma

Mi
We
Me
Mi
Me

Do
Th
Je
Ju
Gi

Fr
Fr
Ve
Vi
Ve

Sa
Sa
Sa
Sá
Sa

So
Su
Di
Do
Do

von
from
de
de
dalle

bis
to
à
a
alle

Das Ende ist am nächsten Tag.
The end is on the next day.
La fin est le lendemain.
El final es al día siguiente.
La fine è il giorno dopo.

Außerhalb dieser Zeit ruht die Lampe und spart Strom. Eine laufende Fahrt wird nie unterbrochen. Mit der Taste geht das Licht immer, danach hört die Lampe 10 Minuten zu.\n\nDie Uhrzeit bekommt die Lampe von dieser App. Verbinde sie etwa einmal im Monat, nach der Zeitumstellung und wenn der Akku ganz leer war.
Outside these times the light rests and saves power. A ride is never interrupted. The button always works, and afterwards the light listens for 10 minutes.\n\nThe light gets the time from this app. Connect it about once a month, after the clocks change and when the battery was completely empty.
En dehors de ces heures, la lampe se repose et économise la batterie. Un trajet en cours n’est jamais interrompu. Le bouton marche toujours, ensuite la lampe écoute pendant 10 minutes.\n\nC’est cette app qui donne l’heure à la lampe. Connecte-la environ une fois par mois, après le changement d’heure et si la batterie a été complètement vide.
Fuera de este horario la luz descansa y ahorra batería. Un trayecto en marcha nunca se interrumpe. El botón funciona siempre y después la luz escucha durante 10 minutos.\n\nLa luz recibe la hora de esta app. Conéctala más o menos una vez al mes, tras el cambio de hora y si la batería se ha agotado del todo.
Fuori da questi orari la luce riposa e risparmia batteria. Un giro in corso non viene mai interrotto. Il pulsante funziona sempre, poi la luce resta in ascolto per 10 minuti.\n\nLa luce riceve l’ora da questa app. Collegala circa una volta al mese, dopo il cambio dell’ora e se la batteria si è scaricata del tutto.

Kleine Status-LED blinkt auch, wenn alles in Ordnung ist
Small status LED also blinks when everything is fine
La petite LED d’état clignote aussi quand tout va bien
El pequeño LED de estado también parpadea cuando todo va bien
Il piccolo LED di stato lampeggia anche quando va tutto bene

Sprache
Language
Langue
Idioma
Lingua

wie der Mac
same as the Mac
comme le Mac
como el Mac
come il Mac

Die App darf deinen Kalender nicht lesen. Erlaube „Voller Zugriff“ unter Systemeinstellungen → Datenschutz & Sicherheit → Kalender. Öffne die App danach neu.
The app is not allowed to read your calendar. Allow full access in System Settings → Privacy & Security → Calendars. Then reopen the app.
L’app n’a pas le droit de lire ton calendrier. Autorise l’accès complet dans Réglages Système → Confidentialité et sécurité → Calendriers. Rouvre ensuite l’app.
La app no puede leer tu calendario. Permite el acceso completo en Ajustes del Sistema → Privacidad y seguridad → Calendarios. Después vuelve a abrir la app.
L’app non può leggere il tuo calendario. Consenti l’accesso completo in Impostazioni di Sistema → Privacy e sicurezza → Calendari. Poi riapri l’app.

Der Mac fragt gleich, ob die App deinen Kalender lesen darf. Sie ändert darin nichts.
The Mac will ask whether the app may read your calendar. It does not change anything in it.
Le Mac va demander si l’app peut lire ton calendrier. Elle n’y change rien.
El Mac preguntará si la app puede leer tu calendario. No cambia nada en él.
Il Mac chiederà se l’app può leggere il tuo calendario. Non modifica nulla.

Kalender
Calendar
Calendrier
Calendario
Calendario

bitte wählen
please choose
à choisir
elegir
da scegliere

Neu einlesen
Read again
Relire
Volver a leer
Rileggi

Vor der ersten Stunde
Before the first event
Avant le premier événement
Antes del primer evento
Prima del primo evento

Nach der letzten
After the last
Après le dernier
Después del último
Dopo l’ultimo

bis 22 Uhr
until 22:00
jusqu’à 22 h
hasta las 22:00
fino alle 22

An Tagen ohne Termine von 7 bis 22 Uhr hören
Listen from 7:00 to 22:00 on days without events
Écouter de 7 h à 22 h les jours sans événement
Escuchar de 7:00 a 22:00 los días sin eventos
Ascolta dalle 7 alle 22 nei giorni senza eventi

In diesem Kalender stehen für die nächsten 6 Wochen keine Termine.
This calendar has no events for the next 6 weeks.
Ce calendrier ne contient aucun événement pour les 6 prochaines semaines.
Este calendario no tiene eventos en las próximas 6 semanas.
Questo calendario non ha eventi per le prossime 6 settimane.

Dann hört die Lampe zu
The light listens at these times
La lampe écoute à ces heures
La luz escucha a estas horas
La luce ascolta in questi orari

und
and
et
y
e

Der Plan auf der Lampe reicht noch {0} Tag.
The schedule on the light lasts {0} more day.
Le planning de la lampe couvre encore {0} jour.
El plan de la luz cubre {0} día más.
Il piano sulla luce dura ancora {0} giorno.

Der Plan auf der Lampe reicht noch {0} Tage.
The schedule on the light lasts {0} more days.
Le planning de la lampe couvre encore {0} jours.
El plan de la luz cubre {0} días más.
Il piano sulla luce dura ancora {0} giorni.

Bei jedem Verbinden bekommt die Lampe die nächsten 6 Wochen. Verbinde sie also alle paar Wochen und wenn sich dein Stundenplan ändert. Ist der Plan abgelaufen, hört die Lampe wieder immer zu. Ganztägige Termine zählen nicht.\n\nMit der Taste geht das Licht immer. Hast du nur einen iCal-Link, füge ihn in der Kalender-App ein: Ablage → Neues Kalenderabonnement.
Each time it connects, the light gets the next 6 weeks. So connect it every few weeks and when your timetable changes. Once the schedule has run out, the light listens all the time again. All-day events do not count.\n\nThe button always works. If you only have an iCal link, add it in the Calendar app: File → New Calendar Subscription.
À chaque connexion, la lampe reçoit les 6 semaines suivantes. Connecte-la donc toutes les deux ou trois semaines et quand ton emploi du temps change. Une fois le planning expiré, la lampe écoute de nouveau en permanence. Les événements d’une journée entière ne comptent pas.\n\nLe bouton marche toujours. Si tu n’as qu’un lien iCal, ajoute-le dans l’app Calendrier : Fichier → Nouvel abonnement à un calendrier.
En cada conexión la luz recibe las próximas 6 semanas. Conéctala cada pocas semanas y cuando cambie tu horario. Cuando el plan termina, la luz vuelve a escuchar siempre. Los eventos de todo el día no cuentan.\n\nEl botón funciona siempre. Si solo tienes un enlace iCal, añádelo en la app Calendario: Archivo → Nueva suscripción a calendario.
A ogni collegamento la luce riceve le 6 settimane successive. Collegala quindi ogni due o tre settimane e quando cambia il tuo orario. Finito il piano, la luce torna ad ascoltare sempre. Gli eventi di un giorno intero non contano.\n\nIl pulsante funziona sempre. Se hai solo un link iCal, aggiungilo nell’app Calendario: File → Nuova iscrizione calendario.

vor {0} s
{0} s ago
il y a {0} s
hace {0} s
{0} s fa

vor {0} min
{0} min ago
il y a {0} min
hace {0} min
{0} min fa

vor {0} h
{0} h ago
il y a {0} h
hace {0} h
{0} h fa

Lampe
Light
Lampe
Luz
Luce

Akku
Battery
Batterie
Batería
Batteria

etwa {0} %
about {0}%
environ {0} %
aprox. {0} %
circa {0}%

unbekannt
unknown
inconnu
desconocido
sconosciuto

{0}, lädt
{0}, charging
{0}, en charge
{0}, cargando
{0}, in carica

Firmware
Firmware
Firmware
Firmware
Firmware

Version {0}
Version {0}
Version {0}
Versión {0}
Versione {0}

gekoppelt
paired
jumelé
enlazado
abbinato

nicht gekoppelt
not paired
non jumelé
no enlazado
non abbinato

Grundeinstellung …
Reset modes…
Réinitialiser les modes…
Restablecer modos…
Ripristina modalità…

Kopplungen löschen …
Delete pairings…
Supprimer les jumelages…
Borrar enlaces…
Elimina abbinamenti…

Update-Modus …
Update mode…
Mode mise à jour…
Modo de actualización…
Modalità aggiornamento…

Ganz ausschalten
Turn off completely
Éteindre complètement
Apagar del todo
Spegni del tutto

Dafür braucht die Lampe Firmware {0} (Firefly-Firmware-{0}.zip).
The light needs firmware {0} for this (Firefly-Firmware-{0}.zip).
Pour cela, la lampe a besoin du firmware {0} (Firefly-Firmware-{0}.zip).
Para esto la luz necesita el firmware {0} (Firefly-Firmware-{0}.zip).
Per questo la luce ha bisogno del firmware {0} (Firefly-Firmware-{0}.zip).

Speichere zuerst deine Änderungen.
Save your changes first.
Enregistre d’abord tes modifications.
Guarda primero tus cambios.
Prima salva le modifiche.

Dann funkt sie nicht mehr, auch iPhone und Uhr können sie nicht einschalten. Ein Druck auf die Taste oder das Ladepad weckt sie. Ohne App: Taste fünfmal schnell drücken.
It then sends no radio signal, and iPhone and watch cannot turn it on either. It wakes up when you press the button or put it on the charging pad. Without the app: press the button five times quickly.
Elle n’émet alors plus rien : ni l’iPhone ni la montre ne peuvent l’allumer. Elle se réveille quand tu appuies sur le bouton ou la poses sur le socle de charge. Sans app : appuie cinq fois rapidement sur le bouton.
Entonces ya no emite nada y ni el iPhone ni el reloj pueden encenderla. Se despierta con el botón o con la base de carga. Sin app: pulsa el botón cinco veces rápido.
A quel punto non trasmette più: nemmeno iPhone e orologio possono accenderla. Si risveglia con il pulsante o sulla base di ricarica. Senza app: premi il pulsante cinque volte velocemente.

Was zuletzt passiert ist
Recent events
Derniers événements
Últimos eventos
Ultimi eventi

Aktualisieren
Refresh
Actualiser
Actualizar
Aggiorna

Alle Modi auf die Grundeinstellung zurücksetzen?
Reset all modes to the defaults?
Remettre tous les modes aux réglages de base ?
¿Restablecer todos los modos?
Ripristinare tutte le modalità?

Alle Kopplungen in der Lampe löschen?
Delete all pairings in the light?
Supprimer tous les jumelages de la lampe ?
¿Borrar todos los enlaces de la luz?
Eliminare tutti gli abbinamenti della luce?

Lampe in den Update-Modus schalten?
Switch the light to update mode?
Passer la lampe en mode mise à jour ?
¿Poner la luz en modo de actualización?
Mettere la luce in modalità aggiornamento?

Zurücksetzen
Reset
Réinitialiser
Restablecer
Ripristina

Update-Modus starten
Start update mode
Lancer le mode mise à jour
Iniciar modo de actualización
Avvia modalità aggiornamento

Abbrechen
Cancel
Annuler
Cancelar
Annulla

Deine Modi in der Lampe werden überschrieben.
Your modes in the light will be overwritten.
Tes modes dans la lampe seront écrasés.
Se sobrescribirán tus modos en la luz.
Le tue modalità nella luce verranno sovrascritte.

iPhone und Uhr musst du danach neu koppeln.
You will have to pair iPhone and watch again.
Tu devras jumeler à nouveau l’iPhone et la montre.
Después tendrás que volver a enlazar el iPhone y el reloj.
Dopo dovrai abbinare di nuovo iPhone e orologio.

Danach kannst du mit nRF Connect eine Firmware auf die Lampe laden. Das Licht geht nicht, bis du das gemacht hast.
You can then load a firmware onto the light with nRF Connect. The light will not work until you have done that.
Tu pourras ensuite installer un firmware sur la lampe avec nRF Connect. La lampe ne s’allumera pas avant.
Después puedes cargar un firmware en la luz con nRF Connect. La luz no funcionará hasta que lo hagas.
Poi puoi caricare un firmware sulla luce con nRF Connect. Fino ad allora la luce non funziona.

Auf der Lampe ist noch eine ältere Firmware
The light still has an older firmware
La lampe a encore un ancien firmware
La luz todavía tiene un firmware antiguo
La luce ha ancora un vecchio firmware

Diese App braucht Firmware {0}. Klicke auf „Update-Modus“ und lade dann Firefly-Firmware-{0}.zip mit nRF Connect auf die Lampe.
This app needs firmware {0}. Click “Update mode”, then load Firefly-Firmware-{0}.zip onto the light with nRF Connect.
Cette app a besoin du firmware {0}. Clique sur « Mode mise à jour », puis installe Firefly-Firmware-{0}.zip sur la lampe avec nRF Connect.
Esta app necesita el firmware {0}. Haz clic en «Modo de actualización» y carga Firefly-Firmware-{0}.zip en la luz con nRF Connect.
Questa app richiede il firmware {0}. Fai clic su «Modalità aggiornamento», poi carica Firefly-Firmware-{0}.zip sulla luce con nRF Connect.

Nicht jetzt
Not now
Pas maintenant
Ahora no
Non ora

Update-Modus
Update mode
Mode mise à jour
Modo de actualización
Modalità aggiornamento

Lampe verbinden
Connect the light
Connecter la lampe
Conectar la luz
Collega la luce

Drück die Taste an der Lampe dreimal schnell.
Press the button on the light three times quickly.
Appuie trois fois rapidement sur le bouton de la lampe.
Pulsa el botón de la luz tres veces rápido.
Premi il pulsante della luce tre volte velocemente.

Die kleine LED blinkt türkis. Die App verbindet sich von selbst.
The small LED blinks turquoise. The app connects by itself.
La petite LED clignote en turquoise. L’app se connecte toute seule.
El LED pequeño parpadea en turquesa. La app se conecta sola.
Il piccolo LED lampeggia in turchese. L’app si collega da sola.

Lampe gefunden, verbinde …
Light found, connecting…
Lampe trouvée, connexion…
Luz encontrada, conectando…
Luce trovata, collegamento…

Suche die Lampe …
Looking for the light…
Recherche de la lampe…
Buscando la luz…
Cerco la luce…

Klappt es nicht oder ist noch Firmware 8 oder 9 drauf? Halte die Taste, bis die LED blau leuchtet, und lass dann los.
Not working, or still on firmware 8 or 9? Hold the button until the LED turns blue, then let go.
Ça ne marche pas, ou la lampe a encore le firmware 8 ou 9 ? Maintiens le bouton jusqu’à ce que la LED devienne bleue, puis relâche.
¿No funciona o todavía tiene el firmware 8 o 9? Mantén pulsado el botón hasta que el LED se ponga azul y suéltalo.
Non funziona o c’è ancora il firmware 8 o 9? Tieni premuto il pulsante finché il LED non diventa blu, poi rilascia.

Deine ungespeicherten Änderungen bleiben erhalten.
Your unsaved changes are kept.
Tes modifications non enregistrées sont conservées.
Tus cambios sin guardar se conservan.
Le modifiche non salvate restano.

Nach oben
Move up
Monter
Subir
Sposta su

Nach unten
Move down
Descendre
Bajar
Sposta giù

Modi der Taste, zum Sortieren ziehen
Button modes, drag to sort
Modes du bouton, glisser pour trier
Modos, arrastra para ordenar
Modalità, trascina per ordinare

Modi der Taste
Button modes
Modes du bouton
Modos del botón
Modalità del pulsante

Modus dazu
Add mode
Ajouter un mode
Añadir modo
Aggiungi modalità

Bitte laden
Please charge
À recharger
Hay que cargarla
Da ricaricare

Der Akku ist leer. Bitte laden.
The battery is empty. Please charge.
La batterie est vide. Recharge-la.
La batería está vacía. Cárgala.
La batteria è scarica. Ricaricala.

Noch nicht gespeichert
Not saved yet
Pas encore enregistré
Aún sin guardar
Non ancora salvato

Verwerfen
Discard
Abandonner
Descartar
Scarta

Fertig
Done
Terminé
Listo
Fine

Lampe wieder für iPhone oder Uhr freigeben
Release the light for iPhone or watch again
Libérer la lampe pour l’iPhone ou la montre
Liberar la luz para el iPhone o el reloj
Libera la luce per iPhone o orologio

Auf Lampe speichern
Save to light
Enregistrer sur la lampe
Guardar en la luz
Salva sulla luce

Morgen brauchst du wahrscheinlich kein Licht.
You probably will not need the light tomorrow.
Demain, tu n’auras sans doute pas besoin de lumière.
Mañana probablemente no necesitarás luz.
Domani probabilmente non ti servirà la luce.

Morgen brauchst du wahrscheinlich etwa {0} %.
You will probably need about {0}% tomorrow.
Demain, il te faudra sans doute environ {0} %.
Mañana necesitarás probablemente alrededor de un {0} %.
Domani ti servirà probabilmente circa il {0}%.

Meistens leuchtet die Lampe an solchen Tagen etwa {0}.
On days like that the light is usually on for about {0}.
Ces jours-là, la lampe reste en général allumée environ {0}.
Esos días la luz suele estar encendida aprox. {0}.
In quei giorni la luce resta accesa di solito circa {0}.

Meistens leuchtet die Lampe an solchen Tagen etwa {0}, zuletzt mit {1}.
On days like that the light is usually on for about {0}, most recently in {1}.
Ces jours-là, la lampe reste en général allumée environ {0}, la dernière fois en {1}.
Esos días la luz suele estar encendida aprox. {0}, la última vez en {1}.
In quei giorni la luce resta accesa di solito circa {0}, l’ultima volta in {1}.

Der Akku reicht noch für etwa {0} solchen Tag.
The battery will last for about {0} more day like that.
La batterie suffit encore pour environ {0} jour de ce type.
La batería alcanza para aprox. {0} día más como ese.
La batteria basta ancora per circa {0} giorno così.

Der Akku reicht noch für etwa {0} solche Tage.
The battery will last for about {0} more days like that.
La batterie suffit encore pour environ {0} jours de ce type.
La batería alcanza para aprox. {0} días más como esos.
La batteria basta ancora per circa {0} giorni così.

Die Lampe lernt noch.
The light is still learning.
La lampe apprend encore.
La luz todavía está aprendiendo.
La luce sta ancora imparando.

Benutze sie ein, zwei Tage ganz normal. Dann schätzt sie, wie viel Akku du am nächsten Tag brauchst.
Use it normally for a day or two. Then it estimates how much battery you will need the next day.
Utilise-la normalement un jour ou deux. Elle estimera ensuite la batterie nécessaire pour le lendemain.
Úsala con normalidad uno o dos días. Después calculará cuánta batería necesitas al día siguiente.
Usala normalmente per uno o due giorni. Poi stimerà quanta batteria ti serve il giorno dopo.

Montag bis Freitag und das Wochenende lernt sie getrennt. Für morgen fehlt ihr noch ein Beispiel.
It learns weekdays and weekends separately. It still needs an example for tomorrow.
Elle apprend séparément la semaine et le week-end. Il lui manque encore un exemple pour demain.
Aprende por separado los días laborables y el fin de semana. Para mañana aún le falta un ejemplo.
Impara separatamente i giorni feriali e il fine settimana. Per domani le manca ancora un esempio.

Den Verbrauch schätzt sie noch grob. Nach ein paar Fahrten und einmal Laden wird es genauer.
Its power use is still a rough estimate. It gets better after a few rides and one charge.
La consommation est encore estimée grossièrement. Ce sera plus précis après quelques trajets et une recharge.
El consumo es todavía una estimación aproximada. Mejora tras unos trayectos y una carga.
Il consumo è ancora una stima approssimativa. Migliora dopo qualche giro e una ricarica.

Bitte heute noch laden.
Please charge it today.
Recharge-la aujourd’hui.
Cárgala hoy mismo.
Ricaricala entro oggi.

Letzte Tage mit Licht
Recent days with light
Derniers jours avec lumière
Últimos días con luz
Ultimi giorni con luce

heute
today
aujourd’hui
hoy
oggi

anderer Modus
other mode
autre mode
otro modo
altra modalità

Ohne App
Without the app
Sans l’app
Sin la app
Senza app

Drück die Taste zweimal schnell: Alle LEDs blinken schwach, einmal für je 10 %. Bei 60 % also sechsmal, nach fünf kommt eine kleine Pause.
Press the button twice quickly: all LEDs blink dimly, once for every 10%. So six times at 60%, with a short pause after five.
Appuie deux fois rapidement sur le bouton : toutes les LED clignotent faiblement, une fois par 10 %. Donc six fois à 60 %, avec une petite pause après cinq.
Pulsa el botón dos veces rápido: todos los LED parpadean débilmente, una vez por cada 10 %. Con un 60 %, seis veces, con una pequeña pausa después de cinco.
Premi il pulsante due volte velocemente: tutti i LED lampeggiano debolmente, una volta ogni 10%. Al 60% quindi sei volte, con una piccola pausa dopo cinque.

Drück die Taste dreimal schnell: Alle LEDs blinken schwach, einmal für je 10 %. Bei 60 % also sechsmal, nach fünf kommt eine kleine Pause.
Press the button three times quickly: all LEDs blink dimly, once for every 10%. So six times at 60%, with a short pause after five.
Appuie trois fois rapidement sur le bouton : toutes les LED clignotent faiblement, une fois par 10 %. Donc six fois à 60 %, avec une petite pause après cinq.
Pulsa el botón tres veces rápido: todos los LED parpadean débilmente, una vez por cada 10 %. Con un 60 %, seis veces, con una pequeña pausa después de cinco.
Premi il pulsante tre volte velocemente: tutti i LED lampeggiano debolmente, una volta ogni 10%. Al 60% quindi sei volte, con una piccola pausa dopo cinque.

Auf dem Ladepad zeigt sie das einmal von selbst. Danach blinkt die kleine LED: rot unter 30 %, gelb unter 80 %, dann grün. Ab 95 % leuchtet sie dauernd grün.
On the charging pad it shows this once by itself. Then the small LED blinks: red below 30%, yellow below 80%, then green. From 95% it stays green.
Sur le socle de charge, elle l’affiche une fois toute seule. Ensuite la petite LED clignote : rouge sous 30 %, jaune sous 80 %, puis vert. À partir de 95 %, elle reste verte.
En la base de carga lo muestra una vez por sí sola. Después el LED pequeño parpadea: rojo por debajo del 30 %, amarillo por debajo del 80 % y luego verde. A partir del 95 % se queda en verde.
Sulla base di ricarica lo mostra una volta da sola. Poi il piccolo LED lampeggia: rosso sotto il 30%, giallo sotto l’80%, poi verde. Dal 95% resta verde.

Akku auf dem iPhone
Battery on the iPhone
Batterie sur l’iPhone
Batería en el iPhone
Batteria sull’iPhone

Einmal koppeln: Klicke zuerst unten auf „Fertig“.\n1. Öffne auf dem iPhone Einstellungen → Bluetooth. Steht dort schon „Firefly“? Tippe auf das (i) und dann auf „Dieses Gerät ignorieren“.\n2. Drück die Taste an der Lampe zweimal schnell. Sie blinkt den Akkustand.\n3. Leg die Lampe aufs Ladepad und warte 2 Minuten. So lange gehört sie noch der Uhr. Drück dabei nichts mehr.\n4. Tippe in den nächsten 4 Minuten unter „Andere Geräte“ auf „Firefly“ und bestätige „Koppeln“. Zu spät? Fang wieder bei Schritt 2 an.
Pair once: first click “Done” below.\n1. On the iPhone, open Settings → Bluetooth. Is “Firefly” already listed? Tap the (i), then “Forget This Device”.\n2. Press the button on the light twice quickly. It blinks the battery level.\n3. Put the light on the charging pad and wait 2 minutes. Until then it still belongs to the watch. Don’t press anything meanwhile.\n4. Within the next 4 minutes, tap “Firefly” under “Other Devices” and confirm “Pair”. Too late? Start again from step 2.
Jumeler une fois : clique d’abord en bas sur « Terminé ».\n1. Sur l’iPhone, ouvre Réglages → Bluetooth. « Firefly » y est déjà ? Touche le (i), puis « Oublier cet appareil ».\n2. Appuie deux fois rapidement sur le bouton de la lampe. Elle clignote pour montrer la batterie.\n3. Pose la lampe sur le socle de charge et attends 2 minutes. Pendant ce temps, elle appartient encore à la montre. N’appuie plus sur rien.\n4. Dans les 4 minutes qui suivent, touche « Firefly » sous « Autres appareils » et confirme « Jumeler ». Trop tard ? Recommence à l’étape 2.
Enlazar una vez: primero haz clic abajo en «Listo».\n1. En el iPhone, abre Ajustes → Bluetooth. ¿Ya aparece «Firefly»? Toca la (i) y luego «Omitir dispositivo».\n2. Pulsa el botón de la luz dos veces rápido. Parpadea para mostrar la batería.\n3. Pon la luz en la base de carga y espera 2 minutos. Hasta entonces sigue siendo del reloj. No pulses nada mientras tanto.\n4. En los 4 minutos siguientes, toca «Firefly» en «Otros dispositivos» y confirma «Enlazar». ¿Demasiado tarde? Vuelve a empezar desde el paso 2.
Abbina una volta: prima fai clic in basso su «Fine».\n1. Sull’iPhone apri Impostazioni → Bluetooth. C’è già «Firefly»? Tocca la (i) e poi «Dissocia questo dispositivo».\n2. Premi il pulsante della luce due volte velocemente. Lampeggia per mostrare la batteria.\n3. Metti la luce sulla base di ricarica e aspetta 2 minuti. Fino ad allora appartiene ancora all’orologio. Nel frattempo non premere nulla.\n4. Entro i 4 minuti successivi tocca «Firefly» in «Altri dispositivi» e conferma «Abbina». Troppo tardi? Ricomincia dal passo 2.

Danach verbindet sich das iPhone auf dem Ladepad normalerweise von selbst. Wenn nicht, tippe die Lampe in den Bluetooth-Einstellungen an.
After that the iPhone normally connects by itself when the light is on the charging pad. If not, tap the light in the Bluetooth settings.
Ensuite, l’iPhone se connecte normalement tout seul quand la lampe est sur le socle de charge. Sinon, touche la lampe dans les réglages Bluetooth.
Después, el iPhone normalmente se conecta solo cuando la luz está en la base de carga. Si no, toca la luz en los ajustes de Bluetooth.
Dopo, l’iPhone di solito si collega da solo quando la luce è sulla base di ricarica. Se non succede, tocca la luce nelle impostazioni Bluetooth.

Der Akku soll dann in den Bluetooth-Einstellungen und im Batterien-Widget stehen. An einem iPhone hat die Anzeige schon geklappt. Ein Ladesymbol erscheint vielleicht nicht.
The battery level should then appear in the Bluetooth settings and in the Batteries widget. It has already worked on one iPhone. A charging symbol may not appear.
Le niveau devrait alors s’afficher dans les réglages Bluetooth et dans le widget Batteries. Cela a déjà fonctionné sur un iPhone. Le symbole de charge n’apparaîtra peut-être pas.
El nivel debería aparecer entonces en los ajustes de Bluetooth y en el widget Baterías. En un iPhone ya ha funcionado. Puede que no aparezca el símbolo de carga.
Il livello dovrebbe poi comparire nelle impostazioni Bluetooth e nel widget Batterie. Su un iPhone ha già funzionato. Il simbolo di ricarica potrebbe non apparire.

Weil die Lampe auf die Uhr hört, verbindet sie sich nur auf dem Ladepad mit dem iPhone.
Because the light listens to the watch, it only connects to the iPhone on the charging pad.
Comme la lampe écoute la montre, elle ne se connecte à l’iPhone que sur le socle de charge.
Como la luz escucha al reloj, solo se conecta al iPhone en la base de carga.
Poiché la luce ascolta l’orologio, si collega all’iPhone solo sulla base di ricarica.

Lädt: {0} %
Charging: {0}%
En charge : {0} %
Cargando: {0} %
In carica: {0}%

Seit dem Auflegen etwa +{0} %.
About +{0}% since it was put on the pad.
Environ +{0} % depuis le début de la charge.
Aprox. +{0} % desde que empezó a cargar.
Circa +{0}% dall’inizio della ricarica.

Blinkt nur der gelbe Ring, solltest du laden: 5-mal nach dem Ausschalten, wenn der Akku nur noch 20 % hat oder morgen wahrscheinlich nicht reicht. 3-mal beim Einschalten, wenn er nur noch 20 % hat.
If only the yellow ring blinks, you should charge: 5 times after turning off if the battery is down to 20% or probably will not last tomorrow. 3 times when turning on if it is down to 20%.
Si seul l’anneau jaune clignote, il faut recharger : 5 fois après l’extinction, s’il ne reste que 20 % ou si la batterie ne suffira sans doute pas demain. 3 fois à l’allumage, s’il ne reste que 20 %.
Si solo parpadea el anillo amarillo, hay que cargar: 5 veces al apagar, si queda un 20 % o si probablemente no alcanza para mañana. 3 veces al encender, si queda un 20 %.
Se lampeggia solo l’anello giallo, devi ricaricare: 5 volte dopo lo spegnimento, se resta il 20% o se domani probabilmente non basta. 3 volte all’accensione, se resta il 20%.

Verlauf
History
Historique
Historial
Andamento

{0} Uhr: {1} %
{0}: {1}%
{0} : {1} %
{0}: {1} %
{0}: {1}%

{0} Uhr: {1} %, am Lader
{0}: {1}%, on the charger
{0} : {1} %, en charge
{0}: {1} %, cargando
{0}: {1}%, in carica

Die Lampe merkt sich ab jetzt jede Stunde den Akkustand. Die Kurve erscheint nach etwa zwei Stunden.
From now on the light records the battery level every hour. The curve appears after about two hours.
La lampe note désormais le niveau de batterie toutes les heures. La courbe apparaît après environ deux heures.
A partir de ahora la luz guarda el nivel de batería cada hora. La curva aparece tras unas dos horas.
Da ora la luce registra il livello della batteria ogni ora. La curva appare dopo circa due ore.

Orange: Licht war an. Die Zahl ist der Modus.
Orange: light was on. The number is the mode.
Orange : la lampe était allumée. Le chiffre est le mode.
Naranja: la luz estaba encendida. El número es el modo.
Arancione: la luce era accesa. Il numero è la modalità.

Orange: Licht war an.
Orange: light was on.
Orange : la lampe était allumée.
Naranja: la luz estaba encendida.
Arancione: la luce era accesa.

{0} Uhr: {1}, {2}
{0}: {1}, {2}
{0} : {1}, {2}
{0}: {1}, {2}
{0}: {1}, {2}

Licht an
Light on
Lumière allumée
Luz encendida
Luce accesa

Grün: am Lader. Dort ist der Wert ungenau und oft etwas zu hoch.
Green: on the charger. The value is less exact there and often a bit too high.
Vert : en charge. La valeur y est moins précise et souvent un peu trop haute.
Verde: cargando. Ahí el valor es menos exacto y a menudo algo alto.
Verde: in carica. Lì il valore è meno preciso e spesso un po’ troppo alto.

Bluetooth ist aus. Bitte oben in der Menüleiste einschalten.
Bluetooth is off. Please turn it on in the menu bar.
Le Bluetooth est désactivé. Active-le dans la barre des menus.
El Bluetooth está desactivado. Actívalo en la barra de menús.
Il Bluetooth è spento. Attivalo nella barra dei menu.

Die App darf kein Bluetooth benutzen. Erlaube es unter Systemeinstellungen → Datenschutz & Sicherheit → Bluetooth.
The app is not allowed to use Bluetooth. Allow it in System Settings → Privacy & Security → Bluetooth.
L’app n’a pas le droit d’utiliser le Bluetooth. Autorise-la dans Réglages Système → Confidentialité et sécurité → Bluetooth.
La app no puede usar Bluetooth. Permítelo en Ajustes del Sistema → Privacidad y seguridad → Bluetooth.
L’app non può usare il Bluetooth. Consentilo in Impostazioni di Sistema → Privacy e sicurezza → Bluetooth.

Dieser Mac hat kein passendes Bluetooth.
This Mac has no suitable Bluetooth.
Ce Mac n’a pas de Bluetooth compatible.
Este Mac no tiene un Bluetooth compatible.
Questo Mac non ha un Bluetooth compatibile.

Lampe gestartet
Light started
Lampe démarrée
Luz iniciada
Luce avviata

Gerät verbunden
Device connected
Appareil connecté
Dispositivo conectado
Dispositivo collegato

Gerät getrennt
Device disconnected
Appareil déconnecté
Dispositivo desconectado
Dispositivo scollegato

Verbindung verschlüsselt
Connection encrypted
Connexion chiffrée
Conexión cifrada
Connessione cifrata

iPhone-Mitteilungen bereit
iPhone notifications ready
Notifications iPhone prêtes
Notificaciones del iPhone listas
Notifiche iPhone pronte

Uhr nutzt den Sensor
Watch is using the sensor
La montre utilise le capteur
El reloj usa el sensor
L’orologio usa il sensore

Uhr nutzt den Sensor nicht mehr
Watch stopped using the sensor
La montre n’utilise plus le capteur
El reloj ya no usa el sensor
L’orologio non usa più il sensore

Befehl: Licht an
Command: light on
Commande : allumer
Orden: encender
Comando: accendi

Befehl: Licht aus
Command: light off
Commande : éteindre
Orden: apagar
Comando: spegni

Taste gedrückt
Button pressed
Bouton pressé
Botón pulsado
Pulsante premuto

Einstell-Modus an
Setup mode on
Mode réglage activé
Modo de ajuste activado
Modalità impostazioni attiva

Einstell-Modus aus
Setup mode off
Mode réglage désactivé
Modo de ajuste desactivado
Modalità impostazioni disattivata

Fremdes Gerät abgelehnt
Unknown device rejected
Appareil inconnu refusé
Dispositivo desconocido rechazado
Dispositivo sconosciuto rifiutato

Akku leer, Licht aus
Battery empty, light off
Batterie vide, lumière éteinte
Batería vacía, luz apagada
Batteria scarica, luce spenta

Automatisch ausgeschaltet
Turned off automatically
Éteinte automatiquement
Apagada automáticamente
Spenta automaticamente

Einstellungen gespeichert
Settings saved
Réglages enregistrés
Ajustes guardados
Impostazioni salvate

Ruhezeit beginnt
Rest period starts
Début du repos
Empieza el descanso
Inizia il riposo

Lampe hört wieder zu
Light is listening again
La lampe écoute de nouveau
La luz vuelve a escuchar
La luce ascolta di nuovo

Kalender-Plan bekommen
Calendar schedule received
Planning du calendrier reçu
Plan del calendario recibido
Piano del calendario ricevuto

Akku-Stand gezeigt
Battery level shown
Niveau de batterie affiché
Nivel de batería mostrado
Livello batteria mostrato

Akku-Warnung gezeigt
Battery warning shown
Alerte de batterie affichée
Aviso de batería mostrado
Avviso batteria mostrato

Ganz ausgeschaltet
Turned off completely
Complètement éteinte
Apagada del todo
Spenta del tutto

Ereignis {0}
Event {0}
Événement {0}
Evento {0}
Evento {0}

Der Kalender ist nicht lesbar. Sieh unter „Allgemein“ nach.
The calendar cannot be read. Check under “General”.
Impossible de lire le calendrier. Regarde sous « Général ».
No se puede leer el calendario. Mira en «General».
Impossibile leggere il calendario. Controlla in «Generale».

Speichere …
Saving…
Enregistrement…
Guardando…
Salvataggio…

Update-Modus: Öffne jetzt nRF Connect auf dem iPhone.
Update mode: now open nRF Connect on the iPhone.
Mode mise à jour : ouvre maintenant nRF Connect sur l’iPhone.
Modo de actualización: abre ahora nRF Connect en el iPhone.
Modalità aggiornamento: apri ora nRF Connect sull’iPhone.

Fertig! Die Lampe hört wieder auf dein iPhone oder deine Uhr.
Done! The light listens to your iPhone or watch again.
Terminé ! La lampe écoute de nouveau ton iPhone ou ta montre.
¡Listo! La luz vuelve a escuchar a tu iPhone o reloj.
Fatto! La luce ascolta di nuovo il tuo iPhone o l’orologio.

iPhone koppeln
Pair iPhone
Jumeler l’iPhone
Enlazar el iPhone
Abbina l’iPhone

iPhone koppeln …
Pair iPhone…
Jumeler l’iPhone…
Enlazar el iPhone…
Abbina l’iPhone…

iPhone jetzt koppeln?
Pair the iPhone now?
Jumeler l’iPhone maintenant ?
¿Enlazar el iPhone ahora?
Abbinare l’iPhone adesso?

Koppeln starten
Start pairing
Démarrer le jumelage
Empezar a enlazar
Avvia abbinamento

Steht „Firefly“ auf dem iPhone schon unter Einstellungen → Bluetooth? Tippe dort zuerst auf das (i) und dann auf „Dieses Gerät ignorieren“.
Is “Firefly” already listed on the iPhone under Settings → Bluetooth? First tap the (i) there, then “Forget This Device”.
« Firefly » apparaît déjà sur l’iPhone dans Réglages → Bluetooth ? Touche d’abord le (i), puis « Oublier cet appareil ».
¿Ya aparece «Firefly» en el iPhone en Ajustes → Bluetooth? Toca primero la (i) y luego «Omitir dispositivo».
Sull’iPhone c’è già «Firefly» in Impostazioni → Bluetooth? Tocca prima la (i) e poi «Dissocia questo dispositivo».

Einmal koppeln: Steht „Firefly“ auf dem iPhone schon unter Einstellungen → Bluetooth? Tippe dort zuerst auf das (i) und dann auf „Dieses Gerät ignorieren“. Klicke danach hier auf den Knopf, dann zeigt dir die App die nächsten Schritte.
Pair once: is “Firefly” already listed on the iPhone under Settings → Bluetooth? First tap the (i) there, then “Forget This Device”. After that, click the button here and the app shows you the next steps.
Jumeler une fois : « Firefly » apparaît déjà sur l’iPhone dans Réglages → Bluetooth ? Touche d’abord le (i), puis « Oublier cet appareil ». Clique ensuite sur le bouton ici et l’app te montre la suite.
Enlazar una vez: ¿ya aparece «Firefly» en el iPhone en Ajustes → Bluetooth? Toca primero la (i) y luego «Omitir dispositivo». Después haz clic aquí en el botón y la app te muestra los siguientes pasos.
Abbina una volta: sull’iPhone c’è già «Firefly» in Impostazioni → Bluetooth? Tocca prima la (i) e poi «Dissocia questo dispositivo». Poi fai clic qui sul pulsante e l’app ti mostra i passi successivi.

Jetzt am iPhone koppeln
Now pair on the iPhone
Jumelle maintenant sur l’iPhone
Ahora enlaza en el iPhone
Ora abbina dall’iPhone

Öffne auf dem iPhone Einstellungen → Bluetooth.
On the iPhone, open Settings → Bluetooth.
Sur l’iPhone, ouvre Réglages → Bluetooth.
En el iPhone, abre Ajustes → Bluetooth.
Sull’iPhone apri Impostazioni → Bluetooth.

Tippe unter „Andere Geräte“ auf „Firefly“ und dann auf „Koppeln“.
Under “Other Devices”, tap “Firefly”, then “Pair”.
Sous « Autres appareils », touche « Firefly », puis « Jumeler ».
En «Otros dispositivos», toca «Firefly» y luego «Enlazar».
In «Altri dispositivi» tocca «Firefly» e poi «Abbina».

Die kleine LED blinkt violett. Wird sie grün, hat es geklappt.
The small LED blinks purple. When it turns green, it worked.
La petite LED clignote en violet. Si elle devient verte, c’est réussi.
El LED pequeño parpadea en violeta. Si se pone verde, ha funcionado.
Il LED piccolo lampeggia in viola. Se diventa verde, ha funzionato.

Du hast 3 Minuten. Drück solange nicht auf die Taste, das bricht ab. Ist noch ein anderes iPhone mit der Lampe gekoppelt? Schalte dort so lange Bluetooth aus. Zu spät? Verbinde die Lampe wieder mit der App und klicke noch einmal auf den Knopf.
You have 3 minutes. Don’t press the button on the light meanwhile, that cancels it. Is another iPhone paired with the light? Turn off Bluetooth there for now. Too late? Connect the light to the app again and click the button once more.
Tu as 3 minutes. N’appuie pas sur le bouton de la lampe entre-temps, cela annule tout. Un autre iPhone est déjà jumelé avec la lampe ? Désactive son Bluetooth pendant ce temps. Trop tard ? Reconnecte la lampe à l’app et clique encore une fois.
Tienes 3 minutos. No pulses mientras tanto el botón de la luz, eso lo cancela. ¿Hay otro iPhone enlazado con la luz? Desactiva mientras tanto su Bluetooth. ¿Demasiado tarde? Conecta otra vez la luz con la app y vuelve a hacer clic.
Hai 3 minuti. Nel frattempo non premere il pulsante della luce, altrimenti si annulla. C’è un altro iPhone abbinato alla luce? Disattiva nel frattempo il suo Bluetooth. Troppo tardi? Ricollega la luce all’app e fai clic di nuovo.

Fahrten
Rides
Trajets
Trayectos
Uscite

In den letzten 7 Tagen
In the last 7 days
Ces 7 derniers jours
En los últimos 7 días
Negli ultimi 7 giorni

1 Fahrt
1 ride
1 trajet
1 trayecto
1 uscita

{0} Fahrten
{0} rides
{0} trajets
{0} trayectos
{0} uscite

{0} mit Licht, zusammen etwa {1} % Akku
{0} with light, about {1}% battery in total
{0} avec lumière, environ {1} % de batterie au total
{0} con luz, en total alrededor del {1} % de batería
{0} con luce, in totale circa il {1}% di batteria

{0} mit Licht
{0} with light
{0} avec lumière
{0} con luz
{0} con luce

Noch keine Fahrt
No rides yet
Pas encore de trajet
Todavía no hay trayectos
Ancora nessuna uscita

Nach der nächsten Fahrt mit Licht steht sie hier.
It will show up here after your next ride with light.
Ton prochain trajet avec lumière apparaîtra ici.
Tu próximo trayecto con luz aparecerá aquí.
La tua prossima uscita con luce comparirà qui.

Tag
Day
Jour
Día
Giorno

Beginn
Start
Début
Inicio
Inizio

Mit Licht
Light on
Avec lumière
Con luz
Con luce

Eingeschaltet
Turned on by
Allumée par
Encendida por
Accesa da

Uhr
Watch
Montre
Reloj
Orologio

Taste oder iPhone
Button or iPhone
Bouton ou iPhone
Botón o iPhone
Pulsante o iPhone

gedimmt
dimmed
tamisée
atenuada
attenuata

Zeit unbekannt
Time unknown
Heure inconnue
Hora desconocida
Ora sconosciuta

„Gedimmt“ heißt: Der Akku wurde knapp und die Akku-Reserve hat das Licht dunkler gemacht.
“Dimmed” means the battery was running low and the battery reserve made the light dimmer.
« Tamisée » veut dire que la batterie était presque vide et que la réserve a baissé la lumière.
«Atenuada» significa que quedaba poca batería y la reserva bajó la luz.
«Attenuata» significa che la batteria era quasi scarica e la riserva ha abbassato la luce.

Nach einem Neustart kennt die Lampe die Uhrzeit erst wieder, wenn sie sich mit der App verbindet. Fahrten davor können ohne Zeit bleiben.
After a restart, the light only knows the time again once it connects to the app. Rides before that may stay without a time.
Après un redémarrage, la lampe ne connaît l’heure qu’une fois connectée à l’app. Les trajets d’avant peuvent rester sans heure.
Después de un reinicio, la luz solo vuelve a saber la hora al conectarse con la app. Los trayectos anteriores pueden quedarse sin hora.
Dopo un riavvio la luce conosce di nuovo l’ora solo quando si collega all’app. Le uscite precedenti possono restare senza ora.

Die Lampe merkt sich die letzten 66 Fahrten. Pausen bis 5 Minuten zählen zur selben Fahrt. Unter 3 Minuten Licht zählt nicht als Fahrt.
The light remembers the last 66 rides. Breaks of up to 5 minutes belong to the same ride. Less than 3 minutes of light does not count as a ride.
La lampe retient les 66 derniers trajets. Les pauses de 5 minutes maximum font partie du même trajet. Moins de 3 minutes de lumière ne compte pas comme un trajet.
La luz recuerda los últimos 66 trayectos. Las pausas de hasta 5 minutos cuentan como el mismo trayecto. Menos de 3 minutos de luz no cuenta como trayecto.
La luce ricorda le ultime 66 uscite. Le pause fino a 5 minuti fanno parte della stessa uscita. Meno di 3 minuti di luce non conta come uscita.

Wird der Akku unterwegs knapp, macht die Lampe das Licht langsam dunkler, höchstens bis auf 30 %. So geht es nicht plötzlich aus und hält länger.
If the battery runs low on the road, the light slowly gets dimmer, down to 30% at most. That way it does not go off suddenly and lasts longer.
Si la batterie faiblit en route, la lumière baisse lentement, jusqu’à 30 % au minimum. Elle ne s’éteint donc pas d’un coup et dure plus longtemps.
Si en marcha queda poca batería, la luz baja poco a poco, como mínimo hasta el 30 %. Así no se apaga de golpe y dura más.
Se durante l’uscita la batteria si sta scaricando, la luce si abbassa lentamente, al minimo fino al 30%. Così non si spegne di colpo e dura di più.

Akku knapp, Licht wird dunkler
Battery low, light gets dimmer
Batterie faible, la lumière baisse
Poca batería, la luz se atenúa
Batteria scarsa, la luce si abbassa

Die Lampe ist ganz aus. Ein Druck auf die Taste schaltet sie wieder ein.
The light is completely off. Press the button to turn it back on.
La lampe est complètement éteinte. Un appui sur le bouton la rallume.
La luz está apagada del todo. Pulsa el botón para volver a encenderla.
La luce è spenta del tutto. Premi il pulsante per riaccenderla.

Die Lampe antwortet nicht. Bitte noch einmal versuchen.
The light is not responding. Please try again.
La lampe ne répond pas. Réessaie.
La luz no responde. Inténtalo de nuevo.
La luce non risponde. Riprova.

Verbindung beim Speichern verloren. Bitte noch einmal speichern.
Connection lost while saving. Please save again.
Connexion perdue pendant l’enregistrement. Enregistre encore une fois.
Se ha perdido la conexión al guardar. Guarda otra vez.
Connessione persa durante il salvataggio. Salva di nuovo.

Die Lampe hat den Befehl nicht bekommen.
The light did not receive the command.
La lampe n’a pas reçu la commande.
La luz no ha recibido la orden.
La luce non ha ricevuto il comando.

Die Lampe hat das abgelehnt.
The light rejected that.
La lampe a refusé.
La luz lo ha rechazado.
La luce ha rifiutato.

Kopplungen gelöscht. Entferne „Firefly“ auch in den Bluetooth-Einstellungen vom iPhone.
Pairings deleted. Also remove “Firefly” in the iPhone’s Bluetooth settings.
Jumelages supprimés. Retire aussi « Firefly » dans les réglages Bluetooth de l’iPhone.
Enlaces borrados. Elimina también «Firefly» en los ajustes de Bluetooth del iPhone.
Abbinamenti eliminati. Rimuovi «Firefly» anche dalle impostazioni Bluetooth dell’iPhone.

Die Einstellungen der Lampe passen nicht zu dieser App.
The light’s settings do not match this app.
Les réglages de la lampe ne correspondent pas à cette app.
Los ajustes de la luz no son compatibles con esta app.
Le impostazioni della luce non sono compatibili con questa app.

Gespeichert ✓
Saved ✓
Enregistré ✓
Guardado ✓
Salvato ✓

Die Lampe hat etwas anderes gespeichert. Bitte noch einmal versuchen.
The light saved something different. Please try again.
La lampe a enregistré autre chose. Réessaie.
La luz ha guardado algo distinto. Inténtalo de nuevo.
La luce ha salvato qualcosa di diverso. Riprova.

Einstellungen von der Lampe gelesen.
Settings read from the light.
Réglages lus depuis la lampe.
Ajustes leídos de la luz.
Impostazioni lette dalla luce.

Wieder verbunden. Deine Änderungen sind noch nicht gespeichert.
Connected again. Your changes are not saved yet.
De nouveau connecté. Tes modifications ne sont pas encore enregistrées.
Conectado de nuevo. Tus cambios aún no están guardados.
Di nuovo collegato. Le modifiche non sono ancora salvate.

Verbrauch
Power use
Consommation
Consumo
Consumo

So viel Akku braucht jeder Modus wahrscheinlich. Das ist eine Schätzung aus Helligkeit und Muster. Steht „gemessen“ da, hat die Lampe nachgemessen.
This is how much battery each mode will probably use. It is an estimate from brightness and pattern. Where it says “measured”, the light has checked it.
Voici la batterie que chaque mode devrait consommer. C’est une estimation d’après la luminosité et le motif. Là où il est écrit « mesuré », la lampe a vérifié.
Esta es la batería que probablemente gasta cada modo. Es una estimación según el brillo y el patrón. Donde pone «medido», la luz lo ha comprobado.
Ecco quanta batteria consuma probabilmente ogni modalità. È una stima in base a luminosità e motivo. Dove c’è scritto «misurato», la luce ha controllato.

etwa {0} % pro Stunde
about {0}% per hour
environ {0} % par heure
aprox. {0} % por hora
circa {0}% all’ora

geschätzt
estimated
estimé
estimado
stimato

gemessen
measured
mesuré
medido
misurato

am sparsamsten
uses least
le plus économe
gasta menos
consuma meno

braucht am meisten
uses most
consomme le plus
gasta más
consuma di più

voller Akku: {0}
full battery: {0}
batterie pleine : {0}
batería llena: {0}
batteria piena: {0}

jetzt noch: {0}
left now: {0}
reste : {0}
quedan: {0}
ora resta: {0}

etwa {0}
about {0}
environ {0}
aprox. {0}
circa {0}

über {0}
over {0}
plus de {0}
más de {0}
oltre {0}

unter {0}
under {0}
moins de {0}
menos de {0}
meno di {0}

insgesamt {0} an
on for {0} in total
allumé {0} au total
usado {0} en total
accesa {0} in totale

noch nicht benutzt
not used yet
pas encore utilisé
aún sin usar
non ancora usata

Zuletzt benutzt
Recently used
Utilisés récemment
Usados hace poco
Usate di recente

Dauer
Duration
Durée
Duración
Durata

Modus
Mode
Mode
Modo
Modalità

früherer Modus
earlier mode
ancien mode
modo anterior
vecchia modalità

bis zu {0} %
up to {0}%
jusqu’à {0} %
hasta {0} %
fino al {0}%

Noch keine Einträge
No entries yet
Rien pour l’instant
Todavía no hay nada
Ancora niente

Nach der nächsten Fahrt mit Licht steht hier, welcher Modus wie lange an war.
After your next ride with light, you will see here which mode was on and for how long.
Après ton prochain trajet avec lumière, tu verras ici quel mode a été allumé et combien de temps.
Después de tu próximo trayecto con luz verás aquí qué modo estuvo encendido y cuánto tiempo.
Dopo la prossima uscita con luce vedrai qui quale modalità è stata accesa e per quanto tempo.

„Früherer Modus“ heißt: Du hast ihn inzwischen geändert oder gelöscht.
“Earlier mode” means you have changed or deleted it since then.
« Ancien mode » veut dire que tu l’as modifié ou supprimé depuis.
«Modo anterior» significa que lo has cambiado o eliminado desde entonces.
«Vecchia modalità» significa che nel frattempo l’hai cambiata o eliminata.

Lese die Werte der Lampe …
Reading values from the light…
Lecture des valeurs de la lampe…
Leyendo los valores de la luz…
Leggo i valori della luce…

Die Lampe hat den Verbrauch noch nicht gelernt. Deshalb sind die Zahlen nur grob geschätzt. Nach ein paar Fahrten und einmal Laden werden sie genauer.
The light has not learned its power use yet, so these numbers are only a rough estimate. They get more accurate after a few rides and one charge.
La lampe n’a pas encore appris sa consommation. Ces chiffres ne sont donc qu’une estimation approximative. Ils seront plus précis après quelques trajets et une recharge.
La luz todavía no ha aprendido su consumo. Por eso estos números son solo una estimación aproximada. Serán más precisos tras unos trayectos y una carga.
La luce non ha ancora imparato il suo consumo. Per questo i numeri sono solo una stima approssimativa. Diventano più precisi dopo qualche uscita e una ricarica.

Die Lampe merkt sich die letzten 66 Einträge. Unter 1 Minute kommt nicht in die Liste, zählt aber bei „insgesamt“ mit. Änderst du einen Modus, gilt er als neuer Modus.
The light remembers the last 66 entries. Less than 1 minute is not listed, but it still counts towards “in total”. If you change a mode, it counts as a new mode.
La lampe retient les 66 dernières entrées. Moins de 1 minute n’apparaît pas dans la liste, mais compte dans « au total ». Si tu modifies un mode, il compte comme un nouveau mode.
La luz recuerda las últimas 66 entradas. Menos de 1 minuto no sale en la lista, pero cuenta en «en total». Si cambias un modo, cuenta como modo nuevo.
La luce ricorda le ultime 66 voci. Meno di 1 minuto non compare nell’elenco, ma conta in «in totale». Se cambi una modalità, vale come nuova.

Licht an: {0} %
Light on: {0}%
Allumée : {0} %
Encendida: {0} %
Accesa: {0}%

Akku der Lampe
Battery of the light
Batterie de la lampe
Batería de la luz
Batteria della luce

Für deine Lampe gibt es Firmware {0} (Firefly-Firmware-{0}.zip). Das Update ist empfohlen, aber kein Muss: Alles, was die Lampe jetzt kann, geht weiter.
Firmware {0} is available for your light (Firefly-Firmware-{0}.zip). The update is recommended, but not required: everything the light can do now keeps working.
Le firmware {0} est disponible pour ta lampe (Firefly-Firmware-{0}.zip). La mise à jour est conseillée, mais pas obligatoire : tout ce que la lampe sait déjà faire continue de marcher.
Hay un firmware {0} para tu luz (Firefly-Firmware-{0}.zip). La actualización es recomendable, pero no obligatoria: todo lo que la luz ya sabe hacer sigue funcionando.
Per la tua luce c’è il firmware {0} (Firefly-Firmware-{0}.zip). L’aggiornamento è consigliato, ma non obbligatorio: tutto quello che la luce sa già fare continua a funzionare.

Die Firmware ist neuer als diese App. Hol dir am besten die App {0}, dann kannst du alles Neue benutzen.
The firmware is newer than this app. It is best to get app {0}, then you can use everything new.
Le firmware est plus récent que cette app. Installe de préférence l’app {0} pour profiter de toutes les nouveautés.
El firmware es más nuevo que esta app. Lo mejor es instalar la app {0} para usar todo lo nuevo.
Il firmware è più recente di questa app. La cosa migliore è installare l’app {0} per usare tutte le novità.

Signale
Signals
Signaux
Señales
Segnali

Auf der Lampe ist noch eine frühe Firmware {0} ohne Signale. Lade Firefly-Firmware-{0}.zip neu auf die Lampe.
The light still has an early firmware {0} without signals. Load Firefly-Firmware-{0}.zip onto the light again.
La lampe a encore un premier firmware {0} sans les signaux. Installe à nouveau Firefly-Firmware-{0}.zip sur la lampe.
La luz todavía tiene un primer firmware {0} sin señales. Vuelve a cargar Firefly-Firmware-{0}.zip en la luz.
La luce ha ancora un primo firmware {0} senza segnali. Carica di nuovo Firefly-Firmware-{0}.zip sulla luce.

Mit einer Fernbedienung zeigt die Lampe auch Bremslicht und Blinker. Änderungen gelten hier sofort, ohne Speichern.
With a remote, the light also shows brake and turn signals. Changes here apply right away, without saving.
Avec une télécommande, la lampe montre aussi le feu stop et les clignotants. Ici, les changements s’appliquent tout de suite, sans enregistrer.
Con un mando, la luz también muestra el freno y los intermitentes. Aquí los cambios valen enseguida, sin guardar.
Con un telecomando, la luce mostra anche freno e frecce. Qui le modifiche valgono subito, senza salvare.

Signale empfangen
Receive signals
Recevoir les signaux
Recibir señales
Ricevi segnali

Kostet etwas Akku, weil die Lampe bei Licht dauernd zuhört.
Uses some battery, because the light keeps listening while it is on.
Consomme un peu de batterie, car la lampe écoute en permanence quand elle est allumée.
Gasta algo de batería, porque la luz escucha todo el tiempo mientras está encendida.
Consuma un po’ di batteria, perché la luce ascolta sempre mentre è accesa.

Kopple zuerst eine Fernbedienung oder gib unten eine Gruppennummer ein.
First pair a remote or enter a group number below.
Jumelle d’abord une télécommande ou saisis un numéro de groupe plus bas.
Primero enlaza un mando o escribe abajo un número de grupo.
Prima abbina un telecomando o inserisci sotto un numero di gruppo.

Die Lampe hört gerade zu.
The light is listening now.
La lampe écoute en ce moment.
La luz está escuchando ahora.
La luce sta ascoltando ora.

Das Zuhören klappt gerade nicht. Die Lampe versucht es gleich noch einmal.
Listening does not work right now. The light will try again shortly.
L’écoute ne marche pas en ce moment. La lampe va bientôt réessayer.
Ahora mismo no puede escuchar. La luz lo intentará otra vez enseguida.
In questo momento l’ascolto non funziona. La luce riproverà tra poco.

Fernbedienung
Remote
Télécommande
Mando
Telecomando

Fernbedienung koppeln
Pair remote
Jumeler la télécommande
Enlazar el mando
Abbina il telecomando

Suche die Fernbedienung, noch {0} s
Looking for the remote, {0} s left
Recherche de la télécommande, encore {0} s
Buscando el mando, quedan {0} s
Cerco il telecomando, ancora {0} s

Starte jetzt das Koppeln an der Fernbedienung und halte sie direkt an die Lampe.
Now start pairing on the remote and hold it right next to the light.
Lance maintenant le jumelage sur la télécommande et tiens-la tout contre la lampe.
Inicia ahora el enlace en el mando y ponlo justo al lado de la luz.
Avvia ora l’abbinamento sul telecomando e tienilo vicinissimo alla luce.

Gehört, aber zu weit weg. Geh näher an die Lampe.
Heard it, but it is too far away. Move closer to the light.
Entendue, mais trop loin. Rapproche-la de la lampe.
Se oye, pero está demasiado lejos. Acércalo a la luz.
Sentito, ma è troppo lontano. Avvicinalo alla luce.

Gekoppelt. Die Lampe kennt jetzt deine Fernbedienung.
Paired. The light now knows your remote.
Jumelée. La lampe connaît maintenant ta télécommande.
Enlazado. La luz ya conoce tu mando.
Abbinato. Ora la luce conosce il tuo telecomando.

Zeit vorbei: Die Fernbedienung war zu weit weg. Halte sie direkt an die Lampe und versuch es noch einmal.
Time is up: the remote was too far away. Hold it right next to the light and try again.
Temps écoulé : la télécommande était trop loin. Tiens-la tout contre la lampe et réessaie.
Se acabó el tiempo: el mando estaba demasiado lejos. Ponlo justo al lado de la luz e inténtalo otra vez.
Tempo scaduto: il telecomando era troppo lontano. Tienilo vicinissimo alla luce e riprova.

Zeit vorbei: Die Lampe hat keine Fernbedienung gehört. Versuch es noch einmal.
Time is up: the light did not hear a remote. Try again.
Temps écoulé : la lampe n’a entendu aucune télécommande. Réessaie.
Se acabó el tiempo: la luz no ha oído ningún mando. Inténtalo otra vez.
Tempo scaduto: la luce non ha sentito nessun telecomando. Riprova.

Wo sitzt die Lampe?
Where is the light mounted?
Où est fixée la lampe ?
¿Dónde está montada la luz?
Dove è montata la luce?

Links
Left
Gauche
Izquierda
Sinistra

Mitte
Middle
Milieu
Centro
Centro

Rechts
Right
Droite
Derecha
Destra

Beide Seiten
Both sides
Deux côtés
Ambos lados
Entrambi i lati

In der Mitte zeigt sie nur den Warnblinker, so wie die Original-Lampe.
In the middle it only shows the hazard lights, like the original light.
Au milieu, elle affiche seulement les feux de détresse, comme la lampe d’origine.
En el centro solo muestra las luces de emergencia, como la luz original.
Al centro mostra solo le quattro frecce, come la luce originale.

Links zeigt sie den linken Blinker und den Warnblinker.
On the left it shows the left turn signal and the hazard lights.
À gauche, elle affiche le clignotant gauche et les feux de détresse.
A la izquierda muestra el intermitente izquierdo y las luces de emergencia.
A sinistra mostra la freccia sinistra e le quattro frecce.

Rechts zeigt sie den rechten Blinker und den Warnblinker.
On the right it shows the right turn signal and the hazard lights.
À droite, elle affiche le clignotant droit et les feux de détresse.
A la derecha muestra el intermitente derecho y las luces de emergencia.
A destra mostra la freccia destra e le quattro frecce.

Sie zeigt beide Blinker. Das ist zum Testen gedacht.
It shows both turn signals. This is meant for testing.
Elle affiche les deux clignotants. C’est prévu pour les tests.
Muestra los dos intermitentes. Es para hacer pruebas.
Mostra entrambe le frecce. Serve per le prove.

Bremslicht
Brake light
Feu stop
Luz de freno
Luce di stop

Blinker
Turn signals
Clignotants
Intermitentes
Frecce

Modus der Gruppe folgen
Follow the group’s mode
Suivre le mode du groupe
Seguir el modo del grupo
Segui la modalità del gruppo

Schaltet ein anderes Licht der Gruppe seinen Modus um, wechselt deine Lampe mit.
When another light in the group changes its mode, your light changes too.
Quand une autre lampe du groupe change de mode, la tienne change aussi.
Cuando otra luz del grupo cambia de modo, la tuya también cambia.
Quando un’altra luce del gruppo cambia modalità, cambia anche la tua.

Rot ist schon ganz hell in Modus {0}. Dort fällt das Bremslicht weniger auf.
Red is already at full brightness in mode {0}. The brake light stands out less there.
Le rouge est déjà au maximum en mode {0}. Le feu stop s’y remarque moins.
El rojo ya está al máximo en el modo {0}. Ahí la luz de freno se nota menos.
Il rosso è già al massimo nella modalità {0}. Lì la luce di stop si nota meno.

Gruppennummer
Group number
Numéro de groupe
Número de grupo
Numero di gruppo

Übernehmen
Apply
Appliquer
Aplicar
Applica

Diese Nummer geht nicht. Nimm eine andere.
This number does not work. Use a different one.
Ce numéro ne marche pas. Prends-en un autre.
Este número no vale. Usa otro.
Questo numero non va bene. Usane un altro.

Gleiche Nummer = gleiche Gruppe. Die Nummer hat 8 Zeichen, nur 0–9 und A–F. Beim Koppeln kommt sie von selbst.
Same number = same group. The number has 8 characters, only 0–9 and A–F. Pairing fills it in for you.
Même numéro = même groupe. Le numéro a 8 caractères, seulement 0–9 et A–F. Le jumelage le remplit tout seul.
Mismo número = mismo grupo. El número tiene 8 caracteres, solo 0–9 y A–F. Al enlazar se rellena solo.
Stesso numero = stesso gruppo. Il numero ha 8 caratteri, solo 0–9 e A–F. Con l’abbinamento si inserisce da solo.

Ausprobieren
Try it out
Essayer
Probar
Prova

Warnblinker
Hazard lights
Feux de détresse
Emergencia
Quattro frecce

Bremse
Brake
Frein
Freno
Freno

Aus
Off
Arrêt
Apagar
Spegni

Die Lampe zeigt gerade: {0}
The light is showing: {0}
La lampe affiche : {0}
La luz muestra ahora: {0}
La luce mostra ora: {0}

nichts
nothing
rien
nada
niente

Links und Rechts zeigt sie nur, wenn oben die passende Seite gewählt ist.
It only shows left and right if the matching side is selected above.
Elle affiche gauche et droite seulement si le bon côté est choisi plus haut.
Solo muestra izquierda y derecha si arriba está elegido el lado correcto.
Mostra sinistra e destra solo se sopra è scelto il lato giusto.

Blinker links
Left turn signal
Clignotant gauche
Intermitente izquierdo
Freccia sinistra

Blinker rechts
Right turn signal
Clignotant droit
Intermitente derecho
Freccia destra

Signal aus
Signal off
Signal éteint
Señal apagada
Segnale spento

Koppeln
Pairing
Jumelage
Enlace
Abbinamento

Gruppe an oder aus
Group on or off
Groupe allumé ou éteint
Grupo encendido o apagado
Gruppo acceso o spento

Licht der Gruppe
Light in the group
Lampe du groupe
Luz del grupo
Luce del gruppo

Nachricht {0}
Message {0}
Message {0}
Mensaje {0}
Messaggio {0}

Zuletzt empfangen
Recently received
Reçu récemment
Recibido hace poco
Ricevuti di recente

Noch nichts. Hier steht, was die Lampe hört, solange diese Seite offen ist.
Nothing yet. This shows what the light hears while this page is open.
Rien pour l’instant. Ici s’affiche ce que la lampe entend tant que cette page est ouverte.
Todavía nada. Aquí aparece lo que oye la luz mientras esta página está abierta.
Ancora niente. Qui compare quello che la luce sente finché questa pagina è aperta.

deine Gruppe
your group
ton groupe
tu grupo
il tuo gruppo

andere Gruppe
other group
autre groupe
otro grupo
altro gruppo

stark
strong
fort
fuerte
forte

mittel
medium
moyen
media
medio

schwach
weak
faible
débil
debole

Seit dem Start gehört: {0}, davon aus deiner Gruppe: {1}
Heard since start: {0}, of these from your group: {1}
Entendus depuis le démarrage : {0}, dont de ton groupe : {1}
Oídos desde el inicio: {0}, de ellos de tu grupo: {1}
Sentiti dall’avvio: {0}, di cui dal tuo gruppo: {1}

Noch nicht mit einer echten Lumos-Fernbedienung getestet. Mit der neueren mit USB-C sollte es klappen, mit älteren nicht.
Not yet tested with a real Lumos remote. It should work with the newer one with USB-C, but not with older ones.
Pas encore testé avec une vraie télécommande Lumos. Cela devrait marcher avec la plus récente en USB-C, mais pas avec les anciennes.
Aún no probado con un mando Lumos de verdad. Debería funcionar con el más nuevo, con USB-C, pero no con los antiguos.
Non ancora provato con un vero telecomando Lumos. Dovrebbe funzionare con quello più nuovo con USB-C, ma non con quelli vecchi.

Fernbedienung gekoppelt
Remote paired
Télécommande jumelée
Mando enlazado
Telecomando abbinato

Keine Fernbedienung gefunden
No remote found
Aucune télécommande trouvée
No se encontró ningún mando
Nessun telecomando trovato

Zuhören hat nicht geklappt
Listening did not work
L’écoute n’a pas marché
No se pudo escuchar
L’ascolto non ha funzionato

{0} %
{0}%
{0} %
{0} %
{0}%

Rohe Messwerte
Raw readings
Mesures brutes
Lecturas en bruto
Valori grezzi

Messwert der Lampe
Reading from the light
Mesure de la lampe
Lectura de la luz
Valore della luce

Direkt aus der Spannung
Straight from the voltage
Directement d’après la tension
Directo del voltaje
Direttamente dalla tensione

Anzeige der Lampe
Shown by the light
Affiché par la lampe
Lo que indica la luz
Indicato dalla luce

Gerade
Right now
En ce moment
Ahora mismo
In questo momento

am Lader: Spannung ist höher
on the charger: voltage is higher
en charge : la tension est plus haute
cargando: el voltaje es más alto
in carica: la tensione è più alta

Licht an: Spannung ist niedriger
light on: voltage is lower
lumière allumée : la tension est plus basse
luz encendida: el voltaje es más bajo
luce accesa: la tensione è più bassa

Licht aus
Light off
Lumière éteinte
Luz apagada
Luce spenta

Messwerte kopieren
Copy readings
Copier les mesures
Copiar lecturas
Copia i valori

{0} Werte, zum Beispiel für Numbers
{0} readings, for example for Numbers
{0} mesures, par exemple pour Numbers
{0} lecturas, por ejemplo para Numbers
{0} valori, per esempio per Numbers

Die Lampe hat noch nichts gemessen.
The light has not measured anything yet.
La lampe n’a encore rien mesuré.
La luz aún no ha medido nada.
La luce non ha ancora misurato nulla.

Die Lampe misst alle 10 Sekunden. Die App merkt sich die Werte nur, solange sie verbunden ist. Volt ist aus dem Messwert berechnet und nicht mit einem Messgerät geprüft.
The light measures every 10 seconds. The app only records while it is connected. Volts are calculated from the reading and not checked with a meter.
La lampe mesure toutes les 10 secondes. L’app n’enregistre que lorsqu’elle est connectée. Les volts sont calculés, pas vérifiés avec un appareil de mesure.
La luz mide cada 10 segundos. La app solo guarda valores mientras está conectada. Los voltios se calculan, no se han comprobado con un medidor.
La luce misura ogni 10 secondi. L’app registra solo mentre è collegata. I volt sono calcolati, non verificati con uno strumento.

Debug-Modus: rohe Akku-Spannung auf der Seite „Akku“ zeigen
Debug mode: show the raw battery voltage on the “Battery” page
Mode débogage : afficher la tension brute sur la page « Batterie »
Modo de depuración: mostrar el voltaje en la página «Batería»
Modalità debug: mostra la tensione grezza nella pagina «Batteria»
"""#
