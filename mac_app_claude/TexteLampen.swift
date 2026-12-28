//#claude  Texte fuer mehrere Lampen, Namen und Bluetooth-Erlaubnis. Bloecke wie in Texte.swift: de, en, fr, es, it
let textsLamps = #"""
Die Lampe meldet sich bei der Uhr als Trittfrequenz-Sensor. Startest du ein Rad-Training, geht das Licht an. Die Mitteilungen vom iPhone gehen solange nicht.\n\nNur beim ersten Mal: speichern, auf „Fertig“ klicken, dann auf der Uhr: Einstellungen → Bluetooth → {0}.
To the watch, the light looks like a cadence sensor. Start a cycling workout and the light turns on. iPhone notifications do not work with this setting.\n\nFirst time only: save, click “Done”, then on the watch: Settings → Bluetooth → {0}.
Pour la montre, la lampe est un capteur de cadence. Quand tu démarres un exercice de vélo, elle s’allume. Les notifications de l’iPhone ne marchent pas avec ce réglage.\n\nLa première fois seulement : enregistre, clique sur « Terminé », puis sur la montre : Réglages → Bluetooth → {0}.
Para el reloj, la luz es un sensor de cadencia. Al empezar un entreno de ciclismo, se enciende. Con este ajuste no funcionan las notificaciones del iPhone.\n\nSolo la primera vez: guarda, haz clic en «Listo» y luego en el reloj: Ajustes → Bluetooth → {0}.
Per l’orologio la luce è un sensore di cadenza. Quando avvii un allenamento in bici, si accende. Con questa impostazione le notifiche dell’iPhone non funzionano.\n\nSolo la prima volta: salva, fai clic su «Fine», poi sull’orologio: Impostazioni → Bluetooth → {0}.

Steht „{0}“ auf dem iPhone schon unter Einstellungen → Bluetooth? Tippe dort zuerst auf das (i) und dann auf „Dieses Gerät ignorieren“.
Is “{0}” already listed on the iPhone under Settings → Bluetooth? First tap the (i) there, then “Forget This Device”.
« {0} » apparaît déjà sur l’iPhone dans Réglages → Bluetooth ? Touche d’abord le (i), puis « Oublier cet appareil ».
¿Ya aparece «{0}» en el iPhone en Ajustes → Bluetooth? Toca primero la (i) y luego «Omitir dispositivo».
Sull’iPhone c’è già «{0}» in Impostazioni → Bluetooth? Tocca prima la (i) e poi «Dissocia questo dispositivo».

Einmal koppeln: Steht „{0}“ auf dem iPhone schon unter Einstellungen → Bluetooth? Tippe dort zuerst auf das (i) und dann auf „Dieses Gerät ignorieren“. Klicke danach hier auf den Knopf, dann zeigt dir die App die nächsten Schritte.
Pair once: is “{0}” already listed on the iPhone under Settings → Bluetooth? First tap the (i) there, then “Forget This Device”. After that, click the button here and the app shows you the next steps.
Jumeler une fois : « {0} » apparaît déjà sur l’iPhone dans Réglages → Bluetooth ? Touche d’abord le (i), puis « Oublier cet appareil ». Clique ensuite sur le bouton ici et l’app te montre la suite.
Enlazar una vez: ¿ya aparece «{0}» en el iPhone en Ajustes → Bluetooth? Toca primero la (i) y luego «Omitir dispositivo». Después haz clic aquí en el botón y la app te muestra los siguientes pasos.
Abbina una volta: sull’iPhone c’è già «{0}» in Impostazioni → Bluetooth? Tocca prima la (i) e poi «Dissocia questo dispositivo». Poi fai clic qui sul pulsante e l’app ti mostra i passi successivi.

Tippe unter „Andere Geräte“ auf „{0}“ und dann auf „Koppeln“.
Under “Other Devices”, tap “{0}”, then “Pair”.
Sous « Autres appareils », touche « {0} », puis « Jumeler ».
En «Otros dispositivos», toca «{0}» y luego «Enlazar».
In «Altri dispositivi» tocca «{0}» e poi «Abbina».

Kopplungen gelöscht. Entferne „{0}“ auch in den Bluetooth-Einstellungen vom iPhone.
Pairings deleted. Also remove “{0}” in the iPhone’s Bluetooth settings.
Jumelages supprimés. Retire aussi « {0} » dans les réglages Bluetooth de l’iPhone.
Enlaces borrados. Elimina también «{0}» en los ajustes de Bluetooth del iPhone.
Abbinamenti eliminati. Rimuovi «{0}» anche dalle impostazioni Bluetooth dell’iPhone.

Gib einen Namen ein.
Enter a name.
Saisis un nom.
Escribe un nombre.
Inserisci un nome.

Der Name ist zu lang: {0} von {1} Plätzen. Umlaute brauchen 2 Plätze, Emojis meistens 4 oder mehr.
The name is too long: {0} of {1} spaces. Letters like ä or é take 2 spaces, emoji usually 4 or more.
Le nom est trop long : {0} places sur {1}. Les lettres comme é prennent 2 places, les emojis souvent 4 ou plus.
El nombre es demasiado largo: {0} de {1} espacios. Las letras como ñ o é ocupan 2, los emojis casi siempre 4 o más.
Il nome è troppo lungo: {0} posti su {1}. Le lettere come è occupano 2 posti, le emoji di solito 4 o più.

{0} von {1} Plätzen
{0} of {1} spaces
{0} places sur {1}
{0} de {1} espacios
{0} posti su {1}

Am Anfang und am Ende darf kein Leerzeichen stehen.
No space allowed at the beginning or end.
Pas d’espace au début ni à la fin.
No puede haber un espacio al principio ni al final.
Niente spazi all’inizio o alla fine.

Der Name enthält ein unsichtbares Zeichen, das nicht geht.
The name contains an invisible character that is not allowed.
Le nom contient un caractère invisible qui n’est pas permis.
El nombre contiene un carácter invisible que no se permite.
Il nome contiene un carattere invisibile non consentito.

„{0}“ darf nicht vorkommen. Die Lumos-App könnte die Lampe sonst verwechseln und eine falsche Firmware aufspielen.
“{0}” is not allowed. The Lumos app could mistake the light for another one and install the wrong firmware.
« {0} » n’est pas permis. L’app Lumos pourrait confondre la lampe et y installer un mauvais firmware.
«{0}» no se permite. La app de Lumos podría confundir la luz e instalarle un firmware equivocado.
«{0}» non è consentito. L’app Lumos potrebbe scambiare la luce per un’altra e installare un firmware sbagliato.

Name der Lampe
Name of the light
Nom de la lampe
Nombre de la luz
Nome della luce

Umbenennen
Rename
Renommer
Cambiar nombre
Rinomina

Zurück zu Firefly
Back to Firefly
Revenir à Firefly
Volver a Firefly
Torna a Firefly

Benenne um …
Renaming…
Changement du nom…
Cambiando el nombre…
Cambio il nome…

Die Lampe heißt jetzt „{0}“.
The light is now called “{0}”.
La lampe s’appelle maintenant « {0} ».
La luz se llama ahora «{0}».
Ora la luce si chiama «{0}».

Das hat nicht geklappt. Die Lampe heißt „{0}“.
That did not work. The light is called “{0}”.
Ça n’a pas marché. La lampe s’appelle « {0} ».
No ha funcionado. La luz se llama «{0}».
Non ha funzionato. La luce si chiama «{0}».

Die Lampe hat den Namen abgelehnt. Sie heißt weiter „{0}“.
The light rejected the name. It is still called “{0}”.
La lampe a refusé le nom. Elle s’appelle toujours « {0} ».
La luz ha rechazado el nombre. Se sigue llamando «{0}».
La luce ha rifiutato il nome. Si chiama ancora «{0}».

Die Lampe verrät ihren Namen gerade nicht. Vielleicht heißt sie trotzdem schon neu.
The light is not telling its name right now. It may already have the new one.
La lampe ne donne pas son nom pour l’instant. Elle a peut-être déjà le nouveau.
La luz no dice su nombre ahora mismo. Quizá ya tenga el nuevo.
La luce al momento non dice il suo nome. Forse ha già quello nuovo.

Verbindung beim Umbenennen verloren. Verbinde die Lampe wieder und sieh nach, wie sie heißt.
Connection lost while renaming. Reconnect the light and check its name.
Connexion perdue pendant le changement de nom. Reconnecte la lampe et vérifie son nom.
Se perdió la conexión al cambiar el nombre. Vuelve a conectar la luz y mira cómo se llama.
Connessione persa durante il cambio di nome. Ricollega la luce e controlla come si chiama.

iPhone und Uhr zeigen vielleicht noch eine Zeit lang den alten Namen. Die Mitteilungen heißen weiter „Firefly an“ und „Firefly aus“.
iPhone and watch may show the old name for a while. The notifications are still called “Firefly an” (on) and “Firefly aus” (off).
L’iPhone et la montre affichent peut-être encore l’ancien nom un moment. Les notifications s’appellent toujours « Firefly an » (allumer) et « Firefly aus » (éteindre).
El iPhone y el reloj pueden mostrar el nombre antiguo durante un tiempo. Las notificaciones se siguen llamando «Firefly an» (encender) y «Firefly aus» (apagar).
iPhone e orologio possono mostrare ancora per un po’ il vecchio nome. Le notifiche si chiamano sempre «Firefly an» (accendi) e «Firefly aus» (spegni).

Umbenennen geht ab Firmware 1.16. Lade dafür Firefly-Firmware-{0}.zip auf die Lampe.
Renaming needs firmware 1.16 or newer. Load Firefly-Firmware-{0}.zip onto the light.
Pour changer le nom, il faut le firmware 1.16 ou plus récent. Charge Firefly-Firmware-{0}.zip sur la lampe.
Para cambiar el nombre hace falta el firmware 1.16 o posterior. Carga Firefly-Firmware-{0}.zip en la luz.
Per cambiare nome serve il firmware 1.16 o successivo. Carica Firefly-Firmware-{0}.zip sulla luce.

Diese Firmware kennt noch keine Namen. Lade Firefly-Firmware-{0}.zip neu auf die Lampe.
This firmware does not support names yet. Load Firefly-Firmware-{0}.zip onto the light again.
Ce firmware ne connaît pas encore les noms. Charge à nouveau Firefly-Firmware-{0}.zip sur la lampe.
Este firmware aún no admite nombres. Vuelve a cargar Firefly-Firmware-{0}.zip en la luz.
Questo firmware non supporta ancora i nomi. Carica di nuovo Firefly-Firmware-{0}.zip sulla luce.

verbunden
connected
connectée
conectada
collegata

Andere Lampe
Other light
Autre lampe
Otra luz
Altra luce

Diese Lampe freigeben und eine andere suchen
Release this light and look for another one
Libérer cette lampe et en chercher une autre
Liberar esta luz y buscar otra
Libera questa luce e cercane un’altra

„{0}“ ist wieder frei. Jetzt die andere Lampe:
“{0}” is free again. Now the other light:
« {0} » est de nouveau libre. Maintenant, l’autre lampe :
«{0}» vuelve a estar libre. Ahora la otra luz:
«{0}» è di nuovo libera. Ora l’altra luce:

Welche Lampe?
Which light?
Quelle lampe ?
¿Qué luz?
Quale luce?

Diese Lampe ist noch da
This light is still here
Cette lampe est encore là
Esta luz sigue aquí
Questa luce è ancora qui

Signal
Signal
Signal
Señal
Segnale

Nicht sicher, welche es ist? Halte sie direkt an den Mac, dann wird ihr Signal stark.
Not sure which one it is? Hold it right next to the Mac and its signal becomes strong.
Tu ne sais pas laquelle c’est ? Tiens-la tout près du Mac, son signal devient fort.
¿No sabes cuál es? Ponla pegada al Mac y su señal será fuerte.
Non sai quale sia? Tienila vicinissima al Mac e il suo segnale diventa forte.

Lampe ohne Namen
Light without a name
Lampe sans nom
Luz sin nombre
Luce senza nome

neu, noch nie verbunden
new, never connected
nouvelle, jamais connectée
nueva, nunca conectada
nuova, mai collegata

zuletzt verbunden: {0}
last connected: {0}
dernière connexion : {0}
última conexión: {0}
ultimo collegamento: {0}

Akku da etwa {0} %
battery then about {0}%
batterie alors à environ {0} %
batería entonces: aprox. {0} %
batteria allora circa {0}%

Kennung {0}
ID {0}
identifiant {0}
identificador {0}
codice {0}

Bekannte Lampen
Known lights
Lampes connues
Luces conocidas
Luci conosciute

Vergessen …
Forget…
Oublier…
Olvidar…
Dimentica…

Vergessen
Forget
Oublier
Olvidar
Dimentica

„{0}“ in der App vergessen?
Forget “{0}” in the app?
Oublier « {0} » dans l’app ?
¿Olvidar «{0}» en la app?
Dimenticare «{0}» nell’app?

Die App vergisst Name, Akkustand, Kalender-Auswahl und ungespeicherte Änderungen dieser Lampe. Kopplungen und Modi in der Lampe bleiben.\n\nVerbindest du sie wieder, ist sie für die App neu. Einen Kalender-Plan musst du dann neu einstellen.
The app forgets the name, battery level, calendar choice and unsaved changes of this light. Pairings and modes in the light stay.\n\nIf you connect it again, it is new to the app. You then have to set up a calendar plan again.
L’app oublie le nom, la batterie, le choix du calendrier et les modifications non enregistrées de cette lampe. Les jumelages et les modes restent dans la lampe.\n\nSi tu la reconnectes, elle est nouvelle pour l’app. Il faudra alors régler à nouveau le calendrier.
La app olvida el nombre, la batería, el calendario elegido y los cambios sin guardar de esta luz. Los enlaces y los modos siguen en la luz.\n\nSi la vuelves a conectar, será nueva para la app. Tendrás que configurar de nuevo el calendario.
L’app dimentica nome, batteria, calendario scelto e modifiche non salvate di questa luce. Abbinamenti e modalità restano nella luce.\n\nSe la ricolleghi, per l’app è nuova. Dovrai impostare di nuovo il calendario.

Ungespeicherte Änderungen bleiben erhalten, bis du die App schließt: {0}
Unsaved changes are kept until you close the app: {0}
Les modifications non enregistrées sont conservées jusqu’à la fermeture de l’app : {0}
Los cambios sin guardar se conservan hasta que cierres la app: {0}
Le modifiche non salvate restano finché non chiudi l’app: {0}

Systemeinstellungen öffnen
Open System Settings
Ouvrir les Réglages Système
Abrir Ajustes del Sistema
Apri Impostazioni di Sistema

Schalte dort „Firefly“ ein. Danach geht es von selbst weiter. Wenn nicht, öffne die App neu.
Turn on “Firefly” there. The app then continues by itself. If not, reopen the app.
Active « Firefly » à cet endroit. L’app continue ensuite toute seule. Sinon, rouvre l’app.
Activa «Firefly» ahí. Después la app sigue sola. Si no, vuelve a abrirla.
Attiva «Firefly» lì. Poi l’app continua da sola. Altrimenti riaprila.

macOS wartet auf deine Erlaubnis
macOS is waiting for your permission
macOS attend ton autorisation
macOS espera tu permiso
macOS aspetta il tuo permesso

Such das Fenster mit der Frage nach Bluetooth.
Find the window asking about Bluetooth.
Cherche la fenêtre qui parle du Bluetooth.
Busca la ventana que pregunta por Bluetooth.
Cerca la finestra che chiede del Bluetooth.

Klicke dort auf „Erlauben“. Danach geht es von selbst weiter.
Click “Allow” there. The app then continues by itself.
Clique sur « Autoriser ». L’app continue ensuite toute seule.
Haz clic en «Permitir». Después la app sigue sola.
Fai clic su «Consenti». Poi l’app continua da sola.

Fenster nicht zu sehen? Drück ctrl + Pfeil nach oben und sieh auch auf den anderen Schreibtischen nach. Hilft das nicht, starte den Mac neu und öffne die App wieder.
Can’t see the window? Press ctrl + up arrow and also check the other desktops. If that doesn’t help, restart the Mac and open the app again.
Tu ne vois pas la fenêtre ? Appuie sur ctrl + flèche vers le haut et regarde aussi les autres bureaux. Si ça ne suffit pas, redémarre le Mac et rouvre l’app.
¿No ves la ventana? Pulsa ctrl + flecha arriba y mira también en los otros escritorios. Si no ayuda, reinicia el Mac y vuelve a abrir la app.
Non vedi la finestra? Premi ctrl + freccia su e guarda anche nelle altre scrivanie. Se non basta, riavvia il Mac e riapri l’app.
"""#
