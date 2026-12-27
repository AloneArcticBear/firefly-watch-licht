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
    static let blocks: [[String]] = table.components(separatedBy: "\n\n").map { $0.split(separator: "\n").map { $0.replacingOccurrences(of: "\\n", with: "\n") } }
    static let map: [String: [String]] = Dictionary(blocks.filter { $0.count == 5 }.map { ($0[0], $0) }, uniquingKeysWith: { a, _ in a })
}
func tr(_ de: String, _ values: Any...) -> String {
    let i = Lang.all.firstIndex { $0.0 == Lang.current }!
    var s = de
    if let row = Lang.map[de] { s = row[i] } else if !de.isEmpty { Lang.missing.insert(de) }
    for (n, v) in values.enumerated() { s = s.replacingOccurrences(of: "{\(n)}", with: "\(v)") }
    // geschuetzte Leerzeichen: vor %, im Franzoesischen auch vor : ? ! und innen an « »
    for t in [" %"] + (Lang.current == "fr" ? [" :", " ?", " !", " »"] : []) { s = s.replacingOccurrences(of: t, with: "\u{A0}" + t.dropFirst()) }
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

Dafür braucht die Lampe Firmware 11 (firefly_v11_dfu.zip).
The light needs firmware 11 for this (firefly_v11_dfu.zip).
Pour cela, la lampe a besoin du firmware 11 (firefly_v11_dfu.zip).
Para esto la luz necesita el firmware 11 (firefly_v11_dfu.zip).
Per questo la luce ha bisogno del firmware 11 (firefly_v11_dfu.zip).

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

Diese App braucht Firmware 11. Klicke auf „Update-Modus“ und lade dann firefly_v11_dfu.zip mit nRF Connect auf die Lampe.
This app needs firmware 11. Click “Update mode”, then load firefly_v11_dfu.zip onto the light with nRF Connect.
Cette app a besoin du firmware 11. Clique sur « Mode mise à jour », puis installe firefly_v11_dfu.zip sur la lampe avec nRF Connect.
Esta app necesita el firmware 11. Haz clic en «Modo de actualización» y carga firefly_v11_dfu.zip en la luz con nRF Connect.
Questa app richiede il firmware 11. Fai clic su «Modalità aggiornamento», poi carica firefly_v11_dfu.zip sulla luce con nRF Connect.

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

Grün: Lampe war am Lader
Green: light was on the charger
Vert : la lampe était en charge
Verde: la luz estaba cargando
Verde: la luce era in carica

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

{0} %
{0}%
{0} %
{0} %
{0}%
"""#
