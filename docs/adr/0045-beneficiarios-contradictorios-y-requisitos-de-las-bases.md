# 0045. Beneficiarios contradictorios y requisitos decisivos leídos en las bases

- Estado: Aceptada
- Fecha: 2026-12-27 (rama `fix/beneficiarios-requisitos`)

## Contexto
Una revisión externa del proyecto señaló dos fallos en la ficha de MITECO (BDNS 923290):

- La información sobre quién puede pedirla se contradecía. La ficha decía «Pueden pedirla asociaciones y ONG» y, a
  la vez, listaba el campo `tiposBeneficiarios` de la BDNS: «personas físicas que no desarrollan actividad
  económica». La primera frase salía de la puntuación (0005): el título dice «interés social», un término que solo
  cuenta en el título (`_TITLE_ONLY_ONG_TERMS`). Con eso la convocatoria sumaba +14 y el motivo decía «Menciona
  expresamente entidades sin ánimo de lucro», lo que tampoco era cierto.
- La ficha no enseñaba los requisitos decisivos de las bases (ámbito estatal, utilidad pública, cuentas auditadas,
  tres años de actividad, entre otros), ni si estaban confirmados o pendientes.

Las bases de 923290 son la Orden TED/898/2023 (BOE-A-2023-17623), que BDNS enlaza en `urlBasesReguladoras`. Es una
orden de ayudas para entidades del tercer sector y sin ánimo de lucro, y contiene esos requisitos. En este caso el
campo de la BDNS es el equivocado. En la referencia congelada (0020) había otras cuatro convocatorias con el mismo
choque entre el texto y el campo de la BDNS: 903544, 928031, 921289 y 923784.

## Decisión
- **Contradicción.** `score_convocatoria` trata aparte el caso en que el texto apunta a entidades sin ánimo de lucro y
  el campo de beneficiarios de la BDNS solo nombra personas físicas o empresas (`_only_persons_or_business`):
  - si las bases leídas admiten entidades sin ánimo de lucro (`ScoreInput.bases_non_profit`), la convocatoria sigue
    elegible (+14). El motivo cita las bases y un aviso marca el dato discordante: «Dato discordante: BDNS indica
    «…», pero las bases admiten entidades sin ánimo de lucro.»;
  - si no las hay o no lo confirman, la elegibilidad queda en «no consta» (`None`), sin bonificación y con el aviso
    «Beneficiarios contradictorios: BDNS indica «…», pero … Comprobar en las bases.».
  - `FitAnalysis.beneficiariesConflict` (`bases` | `sin_resolver`) lo dice a la web y al MCP.
- Un «interés general/social» o un «IRPF» que solo aparece en el título ya no dice que el texto «menciona
  expresamente» entidades sin ánimo de lucro: el motivo dice lo que hay («El título habla de interés general o
  social…»). La nota no cambia.
- **Requisitos de las bases.** En la ingesta, el conector BDNS descarga las bases (`urlBasesReguladoras`, nunca
  `sedeElectronica`) de las convocatorias que conserva:
  - usa la descarga segura de 0019 (`fetch_allowed_pdf`) y solo hosts de `ALLOWED_HOSTS`, que pasa de
    `api/analyze_pdf.py` a `pdf/download.py`;
  - extrae los requisitos con reglas, sin LLM (0005, 0019, 0041): `extract_bases_requirements` en
    `pdf/analyzer.py` busca ámbito estatal, utilidad pública, cuentas auditadas, cuentas depositadas, antigüedad,
    inscripción en registro, sin ánimo de lucro y sede;
  - guarda solo lo que encuentra, cada requisito con la frase que lo dice (`BasesCheck`, en el campo `basesCheck` del
    JSON de la convocatoria);
  - si no hay PDF, no se puede descargar o no tiene texto, el estado es «sin_comprobar» para toda la ficha. No hay
    una lista fija de requisitos «pendientes» ni nada propio de MITECO.
- **Caché.** El resultado se guarda en `fetch_cache` (0021) con la clave `bdns:bases:v{BASES_RULES_VERSION}:{url}`:
  90 días si se leyó o no era un PDF, y 1 día si falló la descarga. Cada ingesta descarga como mucho 120 bases nuevas en 90 s; lo que falte queda
  para la siguiente. `basesCheck` no entra en el hash de contenido, así que una descarga fallida no cuenta como un
  cambio de la convocatoria.
- **Sin migración.** `basesCheck` vive en la columna `data` (jsonb) de `opportunities`.
- **Dónde se ve.**
  - La ficha de la web tiene la sección «Requisitos de las bases» y llama al campo de la BDNS «Beneficiarios según la
    BDNS», con una nota cuando no cuadra.
  - `ver_convocatoria` del MCP devuelve `requisitosBases` y `beneficiariosContradictorios`.
- `SCORING_VERSION` pasa a 20. En `oportunidades.json` se editaron a mano (0020) 923290 (con su `basesCheck`),
  903544, 928031, 904965, 904964, 918045 y 886078.

## Consecuencias
- 923290 sigue en «alto» y como próxima edición (0008, 0014): 77 con las bases leídas, igual que antes, y 63 si no se
  pudieran leer. Sigue en la demo de la portada.
- 903544 y 928031 pasan a «no consta» (50 y 49, siguen en «medio»). Sus bases están en un host fuera de la lista.
- Solo se leen bases de los hosts permitidos (BOE, BOCM, Xunta y otros pocos). Las de los demás boletines autonómicos
  y provinciales quedan «sin comprobar»: menos cobertura a cambio de no descargar de sitios arbitrarios.
- Las reglas buscan palabras: pueden no ver un requisito redactado de otra forma. La ficha lo avisa: que falte uno no
  significa que no se exija.
- Las reglas no distinguen líneas: en 923290 «Sede o domicilio» se cita de la Línea B aunque la convocatoria es de la
  Línea A, y una misma frase puede citarse para dos requisitos (utilidad pública y registro).
- La primera ingesta tras desplegar tarda hasta 90 s más en BDNS.
- 921289 y 923784 también quedan en «no consta». En la paridad no cuentan porque ya llevaban el aviso de 0040.

## Alternativas consideradas
- Ocultar el campo de beneficiarios de la BDNS: escondería el problema en vez de explicarlo.
- Fiarse siempre del campo de la BDNS (−22, «no abierta a ONG»): en 923290 es justo el dato equivocado.
- Una lista fija de requisitos con los no encontrados como «pendientes»: inventaría requisitos que la convocatoria no
  pide.
- Leer las bases con un LLM: 0041 deja la nota y los requisitos a las reglas.
- Descargar de cualquier host público: el SSRF seguiría bloqueado, pero la ingesta bajaría PDFs de URLs que escribe
  un tercero. Se descartó por prudencia.
- Una tabla nueva para los requisitos: no hace falta mientras se lean con la convocatoria y quepan en `data`.
