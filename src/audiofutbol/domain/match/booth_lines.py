"""Conversation scenes for the broadcast booth (relator and analista).

Every key maps to a tuple of *scenes*. A scene is a tuple of ``(role, text)`` turns,
where role is ``"R"`` (relator) or ``"A"`` (analista). Texts may use these fields:
{equipo} (the user's team), {rival}, {estadio}, {ciudad}, {esquema}, {esquema_rival},
{marcador} (user's goals first), {equipo_cambia}, {antes} and {despues}. A scene whose
fields are not all known is skipped, so a missing stadium never becomes an invented one.

Score situations, always from the user's team point of view:
gana, pierde, empate, cero, goleada_favor, goleada_contra.
"""

from __future__ import annotations

Scene = tuple[tuple[str, str], ...]

BOOTH_LINES: dict[str, tuple[Scene, ...]] = {
    # ------------------------------------------------------------------ Saludos
    "saludo": (
        (
            ("R", "¡Muy buenas noches, amigos aficionados! Bienvenidos a esta transmisión de AudioFútbol, junto a mi compañero, el analista."),
            ("A", "Muy buenas noches a todos. Qué gusto acompañarlos en una noche de fútbol."),
        ),
        (
            ("R", "Buenas, buenas, queridos oyentes. Desde {estadio}, en {ciudad}, les damos la bienvenida a este partido."),
            ("A", "Gracias, relator. Hoy hay mucho por analizar, así que vamos a abrir bien los oídos."),
        ),
        (
            ("R", "Amigos, ¡qué gusto saludarlos! Hoy se enfrentan {equipo} y {rival}, y tenemos todo listo para disfrutar."),
            ("A", "Gracias, relator. Un saludo muy especial a todos los que nos escuchan, con auriculares o sin ellos."),
        ),
        (
            ("R", "Saludamos a toda la audiencia que nos acompaña. Hoy juegan {equipo} y {rival}, y el micrófono ya está encendido."),
            ("A", "Y las ganas también. Vamos a ver qué nos regala esta noche el fútbol."),
        ),
        (
            ("R", "¡Muy buenas a todos! Estamos en la cabina de transmisión, con el balón a punto de rodar."),
            ("A", "Buenas, y que sea un partido de los que se platican al día siguiente."),
        ),
        (
            ("R", "Qué tal, amigos. Les damos la bienvenida a {estadio}, donde hoy se juega este encuentro."),
            ("A", "Bienvenidos todos. Les prometo un análisis honesto, aunque a veces duela."),
        ),
    ),
    "saludo_final": (
        (
            ("R", "¡Muy buenas noches, amigos! Noche de gala: se juega la gran final, {equipo} contra {rival}."),
            ("A", "Una final no se juega, se vive. Que nadie se mueva de su lugar."),
        ),
        (
            ("R", "Queridos oyentes, bienvenidos a una final. Aquí no hay mañana: hay una copa y dos equipos que la quieren."),
            ("A", "Y los nervios, relator. Los nervios también juegan, y hoy se van a notar."),
        ),
        (
            ("R", "Saludamos a todos desde {estadio}, escenario de esta gran final entre {equipo} y {rival}."),
            ("A", "Un honor estar aquí. Prepárense, porque una final siempre guarda sorpresas."),
        ),
    ),
    "segundo_tiempo": (
        (
            ("R", "Regresamos a {estadio}. Comienza la segunda mitad."),
            ("A", "Veamos cómo salen los dos equipos después de los ajustes del descanso."),
        ),
        (
            ("R", "Vuelven los jugadores a la cancha. Se reanuda el partido, amigos."),
            ("A", "Atención a los primeros minutos: casi siempre dicen mucho de lo que se habló en el vestuario."),
        ),
        (
            ("R", "Regresamos a la cabina y la pelota ya está lista para volver a rodar."),
            ("A", "Ojalá el segundo tiempo nos regale más de lo que vimos en el primero."),
        ),
    ),
    "despedida": (
        (
            ("R", "Hasta aquí nuestra transmisión. Gracias por acompañarnos, amigos."),
            ("A", "Gracias a todos. Nos escuchamos en el próximo partido."),
        ),
        (
            ("R", "Les agradecemos su atención y su paciencia. Fue un gusto estar en la cabina."),
            ("A", "Cuídense mucho y sigan disfrutando del fútbol. ¡Hasta la próxima!"),
        ),
        (
            ("R", "Nos despedimos desde {estadio}. ¡Muchas gracias y buenas noches!"),
            ("A", "Buenas noches a todos, y hasta pronto."),
        ),
        (
            ("R", "Se apaga el micrófono, pero no las ganas de fútbol. ¡Gracias por escucharnos!"),
            ("A", "Que descansen y nos vemos pronto, con otro partido y otra historia."),
        ),
    ),
    # --------------------------------------------------- Después de la alineación
    "alineacion.intro": (
        (("R", "Ya están los once de cada lado. Veamos cómo se paran sobre la cancha."),),
        (("R", "Se acomodan los equipos en el terreno de juego. Aquí empieza la parte táctica."),),
        (("R", "Alineaciones confirmadas. Le paso la palabra al analista para hablar del planteamiento."),),
    ),
    "alineacion.equipo.ofensivo": (
        (("A", "{equipo} sale con {esquema}, un dibujo muy ofensivo. Quiere tener el balón y llevar el partido al campo de {rival}."),),
        (("A", "Con {esquema}, {equipo} apuesta por la presión alta y por llegar con mucha gente al área."),),
        (("A", "Ojo con el {esquema} de {equipo}: mucha gente arriba y la idea clara de atacar desde el pitazo inicial."),),
    ),
    "alineacion.equipo.equilibrado": (
        (("A", "{equipo} se para con {esquema}, un esquema equilibrado: orden atrás, control en el medio y salida con calma."),),
        (("A", "Con {esquema}, {equipo} busca no descuidar ninguna zona. Un planteamiento de equipo que sabe lo que quiere."),),
        (("A", "Un {esquema} muy sensato para {equipo}: ni se arriesga de más ni se encierra."),),
    ),
    "alineacion.equipo.defensivo": (
        (("A", "{equipo} se cierra con {esquema}, con línea de cinco atrás. Paciencia, orden y salir de contragolpe."),),
        (("A", "Con {esquema}, {equipo} prefiere no arriesgar y esperar el error de {rival}."),),
        (("A", "Mucha gente atrás en el {esquema} de {equipo}: aquí lo primero es no recibir gol."),),
    ),
    "alineacion.rival.ofensivo": (
        (("A", "Del otro lado, {rival} sale con {esquema_rival}, muy ofensivo. Va a buscar abrir la cancha y sorprender."),),
        (("A", "{rival} también viene a atacar con {esquema_rival}. Puede ser un partido de ida y vuelta."),),
    ),
    "alineacion.rival.equilibrado": (
        (("A", "{rival} responde con {esquema_rival}, un dibujo equilibrado. Se ve un equipo ordenado."),),
        (("A", "Con {esquema_rival}, {rival} propone un partido de mucha lectura táctica."),),
    ),
    "alineacion.rival.defensivo": (
        (("A", "{rival} se cierra con {esquema_rival}. Va a esperar atrás y salir rápido."),),
        (("A", "Mucho cuidado: con {esquema_rival}, {rival} quiere hacer un muro y jugar a la contra."),),
    ),
    # ------------------------------------------------------------------- Clima
    "clima.lluvia": (
        (
            ("R", "Y miren cómo se pone el cielo en {ciudad}: es una noche lluviosa y el agua no da tregua."),
            ("A", "Con la cancha mojada, el balón va a correr más rápido. Cuidado con las barridas y con los rebotes del portero."),
        ),
        (
            ("R", "Cae agua sobre {estadio}. La lluvia brilla bajo los reflectores."),
            ("A", "Con este aguacero, los tiros rasantes van a ser un arma y los pases largos se van a complicar."),
        ),
        (
            ("R", "Noche de lluvia, de esas que le dan sabor al fútbol."),
            ("A", "Y que le quitan precisión a los pases. Ganará el que mejor controle el balón y los nervios."),
        ),
    ),
    "clima.viento": (
        (
            ("R", "Sopla un viento fuerte esta noche. Las banderas del estadio no paran de moverse."),
            ("A", "Eso va a afectar los centros y los balones largos. Los porteros van a sufrir con los saques de meta."),
        ),
        (
            ("R", "Hay un viento fuerte en {estadio}, y se siente en cada despeje."),
            ("A", "Con este viento, el balón puede cambiar de rumbo en el aire. Conviene jugar rápido y por el piso."),
        ),
        (
            ("R", "Noche ventosa, amigos. Hasta el balón parece tener su propia opinión."),
            ("A", "Y la va a dar en cada tiro de esquina. Ojo con los centros."),
        ),
    ),
    "clima.despejado": (
        (
            ("R", "Qué noche tan bonita: el cielo está completamente despejado."),
            ("A", "Condiciones ideales para el fútbol. Aquí no hay excusas: quien juegue mejor se llevará el partido."),
        ),
        (
            ("R", "No hay una sola nube en {ciudad}. Noche despejada y gradas llenas de ilusión."),
            ("A", "Un clima perfecto. Esperemos mucho toque y mucho espectáculo."),
        ),
        (
            ("R", "Cielo limpio sobre {estadio}. Así da gusto narrar un partido."),
            ("A", "Y así da gusto analizarlo. Con este clima, el balón va a rodar a toda velocidad."),
        ),
    ),
    "clima.nublado": (
        (
            ("R", "Noche fresca y nublada, de esas que invitan a ver fútbol."),
            ("A", "El clima ayuda a correr los noventa minutos sin tanto desgaste."),
        ),
        (
            ("R", "El cielo está cubierto en {ciudad}, pero el ambiente está que arde."),
            ("A", "Un clima fresco, ideal para un partido intenso, de mucha presión y mucho ritmo."),
        ),
    ),
    # ----------------------------------------------- Descanso, tras el resumen
    "descanso.gana": (
        (
            ("R", "Se termina el primer tiempo y {equipo} se va ganando. El marcador está {marcador}."),
            ("A", "Hasta ahora, {equipo} ha sabido hacer daño. El reto del segundo tiempo es no regalar espacios y cerrar bien."),
        ),
        (
            ("R", "Descanso con ventaja para {equipo}, pero el partido todavía no está definido."),
            ("A", "Exacto. {rival} va a mover piezas y va a salir con más ímpetu. Hay que mantener el orden y la concentración."),
        ),
        (
            ("R", "{equipo} se va al vestidor arriba en el marcador, {marcador}."),
            ("A", "Una ventaja valiosa, pero engañosa. Si baja la intensidad, {rival} se mete en el partido."),
        ),
    ),
    "descanso.pierde": (
        (
            ("R", "Se acaba la primera mitad y {equipo} se va perdiendo, {marcador}. Hay trabajo en el vestuario."),
            ("A", "Hay que corregir atrás y darle más ideas al ataque. Un cambio de esquema o piernas frescas podrían revivir al equipo."),
        ),
        (
            ("R", "Silencio en las gradas al descanso: {equipo} está abajo en el marcador."),
            ("A", "Todavía hay tiempo. Si se ajusta el medio campo y se gana la segunda jugada, el partido se puede dar vuelta."),
        ),
        (
            ("R", "{rival} se va arriba al descanso. ¿Qué les dirá el entrenador a sus jugadores?"),
            ("A", "Seguramente pedirá más presión arriba y más intensidad. Con el marcador así, hay que arriesgar."),
        ),
    ),
    "descanso.empate": (
        (
            ("R", "Primer tiempo parejo: {marcador} al descanso."),
            ("A", "Dos equipos que se respetan. En el segundo tiempo va a ganar el que se anime a arriesgar un poco más."),
        ),
        (
            ("R", "Todo igual en el marcador, {marcador}. ¿Quién se llevará el partido?"),
            ("A", "Se definirá en los detalles: una jugada a balón parado, un error, un cambio bien pensado."),
        ),
    ),
    "descanso.cero": (
        (
            ("R", "Cero a cero al descanso. Los porteros no han tenido mucho trabajo."),
            ("A", "Mucho orden y poca claridad. Hay que soltarse un poco más, porque así el partido se vuelve un ajedrez."),
        ),
        (
            ("R", "Se va el primer tiempo sin goles. Las donitas todavía están calientes."),
            ("A", "Ojalá que en el segundo tiempo alguien se acuerde de que hay portería."),
        ),
    ),
    "descanso.goleada_favor": (
        (
            ("R", "¡Qué primer tiempo de {equipo}! Se van al descanso con una ventaja de {marcador}."),
            ("A", "Una exhibición. Ahora el reto es no relajarse: con una ventaja grande, a veces el peligro es la confianza."),
        ),
    ),
    "descanso.goleada_contra": (
        (
            ("R", "Descanso con un marcador muy pesado para {equipo}: {marcador}."),
            ("A", "Hay que levantar el ánimo y cerrar los espacios. Lo importante ahora es que la diferencia no crezca."),
        ),
    ),
    # ----------------------------------------------- Después de los cambios
    "cambio.intro": (
        (("R", "Movimiento en el banquillo de {equipo_cambia}."),),
        (("R", "Hay cambios en {equipo_cambia}. Veamos qué propone el entrenador."),),
        (("R", "{equipo_cambia} mueve piezas desde el banquillo."),),
    ),
    "cambio.ataque.gana": (
        (("A", "{equipo_cambia} pasa de {antes} a {despues}. Aunque va ganando, quiere seguir atacando para sentenciar el partido."),),
        (("A", "De {antes} a {despues}: con ventaja en el marcador, {equipo_cambia} no se encierra y sigue buscando el gol."),),
    ),
    "cambio.ataque.pierde": (
        (("A", "Cambio de dibujo, de {antes} a {despues}. {equipo_cambia} va perdiendo y se la juega al ataque, con más gente al frente."),),
        (("A", "{equipo_cambia} necesita goles y lo dice con el esquema: de {antes} a {despues}, con más gente arriba."),),
    ),
    "cambio.ataque.empata": (
        (("A", "De {antes} a {despues}: {equipo_cambia} suma ofensiva para romper el empate."),),
        (("A", "Con el marcador igualado, {equipo_cambia} cambia a {despues} y se anima a arriesgar."),),
    ),
    "cambio.defensa.gana": (
        (("A", "{equipo_cambia} cierra el partido: de {antes} a {despues}. Con la ventaja, quiere proteger el resultado."),),
        (("A", "De {antes} a {despues}: {equipo_cambia} mete más gente atrás para administrar la ventaja."),),
    ),
    "cambio.defensa.pierde": (
        (("A", "Curioso: {equipo_cambia} va perdiendo y se cierra, de {antes} a {despues}. Quizá busque no sufrir más antes de reordenarse."),),
        (("A", "{equipo_cambia} refuerza la zaga, de {antes} a {despues}. Primero quiere frenar la herida y después buscar el empate."),),
    ),
    "cambio.defensa.empata": (
        (("A", "{equipo_cambia} se reacomoda de {antes} a {despues} y se vuelve más sólido. No quiere perder."),),
        (("A", "De {antes} a {despues}: {equipo_cambia} prefiere asegurar el punto antes que arriesgarse."),),
    ),
    "cambio.medio.gana": (
        (("A", "Más control en el medio: {equipo_cambia} pasa de {antes} a {despues} para administrar la posesión."),),
        (("A", "{equipo_cambia} refuerza la zona de creación, de {antes} a {despues}, para dormir el partido con el balón."),),
    ),
    "cambio.medio.pierde": (
        (("A", "{equipo_cambia} refuerza el medio campo, de {antes} a {despues}. Necesita recuperar el balón para volver al partido."),),
        (("A", "De {antes} a {despues}: {equipo_cambia} busca ganar la batalla del medio para construir desde ahí la remontada."),),
    ),
    "cambio.medio.empata": (
        (("A", "De {antes} a {despues}: {equipo_cambia} apuesta por mandar en el medio y ver qué pasa."),),
        (("A", "{equipo_cambia} cambia el equilibrio de sus líneas, de {antes} a {despues}, y pide más pelota."),),
    ),
    "cambio.mismo.gana": (
        (("A", "{equipo_cambia} mantiene el {despues}, pero con piernas frescas. Quiere sostener la ventaja con intensidad."),),
        (("A", "Mismo dibujo, {despues}, pero con otros nombres. {equipo_cambia} protege lo que tiene."),),
    ),
    "cambio.mismo.pierde": (
        (("A", "Mismo dibujo, {despues}, pero con otros nombres. {equipo_cambia} busca encender el partido."),),
        (("A", "{equipo_cambia} no toca el esquema, {despues}, pero cambia hombres para buscar una chispa."),),
    ),
    "cambio.mismo.empata": (
        (("A", "{equipo_cambia} no toca el esquema, {despues}, pero renueva piernas para lo que resta del partido."),),
        (("A", "Cambio de nombres y no de dibujo: {equipo_cambia} sigue con {despues}, pero con aire fresco."),),
    ),
    # ---------------------------------------------- Final: relator y analista
    "final.gana": (
        (
            ("R", "Termina el partido y {equipo} se lleva la victoria. {marcador}, amigos."),
            ("A", "Merecido. Fue un equipo más ordenado y aprovechó mejor sus llegadas."),
            ("R", "¿Cuál fue la clave?"),
            ("A", "Los ajustes tácticos del segundo tiempo y la concentración en los momentos importantes."),
        ),
        (
            ("R", "Final del partido: {marcador} a favor de {equipo}. La afición se va contenta."),
            ("A", "Y con razón. Se dejaron todo en la cancha, y el resultado les hace justicia."),
            ("R", "Tres puntos de oro para {equipo}."),
            ("A", "Sin duda. Ahora toca pensar en lo que viene, sin confiarse."),
        ),
        (
            ("R", "Se acabó. {equipo} gana {marcador} y {rival} se queda con las ganas."),
            ("A", "{rival} lo intentó, pero {equipo} supo golpear cuando tuvo que hacerlo."),
            ("R", "Una victoria que sabe a gloria."),
            ("A", "Y que da confianza para lo que viene."),
        ),
    ),
    "final.pierde": (
        (
            ("R", "Se acabó el partido. {equipo} cae ante {rival}, {marcador}."),
            ("A", "Un golpe duro. Atrás estuvo frágil y arriba le faltó claridad."),
            ("R", "¿Qué tiene que corregir el entrenador?"),
            ("A", "Mucho: la salida desde atrás, las marcas y la definición. Pero hay tiempo para levantarse."),
        ),
        (
            ("R", "Final del encuentro: {rival} se impone, {marcador} en el marcador final."),
            ("A", "{rival} fue más efectivo con lo poco que tuvo."),
            ("R", "Y {equipo} se va con las manos vacías."),
            ("A", "Pero con tiempo para aprender. El fútbol siempre da revancha."),
        ),
        (
            ("R", "Termina el partido y {equipo} no pudo con {rival}. {marcador}."),
            ("A", "Faltó contundencia y sobraron errores. Así es muy difícil ganar."),
            ("R", "¿Se puede dar vuelta a la página?"),
            ("A", "Se debe. Lo que viene exige cabeza fría y trabajo."),
        ),
    ),
    "final.empate": (
        (
            ("R", "Termina el partido: {marcador}. Se reparten los puntos."),
            ("A", "Un resultado justo. Los dos tuvieron sus momentos, pero ninguno terminó de definir."),
            ("R", "¿Quién se queda con el sabor más amargo?"),
            ("A", "Depende de cómo se mire: {equipo} pudo ganar, pero {rival} también pudo llevarse el partido."),
        ),
        (
            ("R", "Final del encuentro, empate {marcador}. Todo se queda igual."),
            ("A", "Un punto que sirve, pero que deja la sensación de que se pudo más."),
            ("R", "Así es el fútbol."),
            ("A", "Así es, y por eso nos gusta tanto."),
        ),
    ),
    "final.cero": (
        (
            ("R", "Final del partido: cero a cero. Los porteros se van con el uniforme limpio."),
            ("A", "Mucho orden, pocas ideas. Ninguno quiso arriesgar y el marcador lo refleja."),
            ("R", "Será para la próxima, amigos."),
            ("A", "Con suerte, la próxima vez alguien se acuerde de dónde está la portería."),
        ),
        (
            ("R", "Termina el encuentro sin goles. Ni una red se movió."),
            ("A", "Dos equipos que se cuidaron demasiado. Faltó atrevimiento."),
            ("R", "Pues gracias por la paciencia, queridos oyentes."),
            ("A", "Prometemos que el próximo será mejor."),
        ),
    ),
    "final.goleada_favor": (
        (
            ("R", "¡Se acabó! {equipo} golea por {marcador}. ¡Qué noche, amigos!"),
            ("A", "Una exhibición completa: orden, intensidad y puntería."),
            ("R", "¡Mensaje claro para todos los rivales!"),
            ("A", "Totalmente. Cuando un equipo juega así, se vuelve un candidato serio."),
        ),
        (
            ("R", "Goleada de {equipo}, {marcador}. A {rival} se le va a hacer largo el regreso a casa."),
            ("A", "No hubo partido: hubo una clase de fútbol."),
            ("R", "¡Qué manera de celebrar!"),
            ("A", "Que disfruten, pero sin olvidar que lo difícil es mantener este nivel."),
        ),
    ),
    "final.goleada_contra": (
        (
            ("R", "Final del partido y una noche para olvidar: {equipo} cae por {marcador}."),
            ("A", "Una derrota muy dura. Hay que dar vuelta a la página cuanto antes."),
            ("R", "¿Se puede aprender algo de una noche así?"),
            ("A", "Siempre. Y lo primero es no perder la cabeza ni la confianza."),
        ),
        (
            ("R", "{rival} golea, {marcador}, y {equipo} tendrá mucho que revisar."),
            ("A", "Hoy todo salió mal. Lo bueno de una goleada es que no deja dudas de qué corregir."),
            ("R", "Entonces, a trabajar."),
            ("A", "A trabajar y a levantar la cabeza."),
        ),
    ),
    "final.penales_gana": (
        (
            ("R", "¡Se define desde los once pasos! {equipo} gana en los penales."),
            ("A", "Qué nervios, qué tensión. Aquí se premió al que tuvo más sangre fría."),
            ("R", "Una noche para el recuerdo."),
            ("A", "Sin duda. Los penales son una lotería, pero también son carácter."),
        ),
    ),
    "final.penales_pierde": (
        (
            ("R", "Se define en los penales y {rival} se queda con el pase."),
            ("A", "Duele mucho perder así, después de tanto esfuerzo en la cancha."),
            ("R", "Los penales no perdonan."),
            ("A", "Y no todo se puede entrenar: ahí se juega con la cabeza y con el corazón."),
        ),
    ),
}
