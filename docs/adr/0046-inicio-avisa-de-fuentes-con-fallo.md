# 0046. Inicio y la barra lateral avisan de las fuentes con fallo

- Estado: Aceptada
- Fecha: 2026-12-27 (rama `fix/aviso-fallo-parcial`)

## Contexto
Una revisión externa del proyecto señaló que un fallo parcial no se ve en Inicio: si una fuente falla y las demás
van bien, la barra lateral dice «Datos de hoy, 9:02» sin más, y solo la pantalla Fuentes lo muestra (con su
etiqueta «Error» o «Parcial»). Inicio solo avisaba cuando la ingesta entera llevaba más de 36 h sin terminar bien
([0011](0011-ingesta-diaria-sin-boton-de-recarga.md)). El equipo trabaja en Inicio, así que podía fiarse de una lista
a la que le faltaban las convocatorias de una fuente.

`sources[].status` de `/api/oportunidades` ya refleja la última ingesta de cada fuente (`read_sources` en
`backend/app/api/state.py` lee la última fila de `source_runs` de cada una; una fuente que se cuelga o se pasa de
tiempo también deja su fila con «error»). No hace falta cambiar el backend.

## Decisión
- Una sola clasificación, `sourceState` en `src/components/radar/source-health.ts`, decide qué significa el estado de
  cada fuente. Fuentes dibuja su etiqueta con ella y `failingSources` cuenta con ella las que fallan, así que las
  pantallas no pueden contar distinto.
- Cuenta como **fuente con fallo**:
  - `error`;
  - `partial`, salvo la lista de programas de empresas (`rsc`). Para el resto de fuentes «partial» siempre significa
    datos perdidos. Puede que hayan fallado algunas búsquedas o días (BOE, BDNS, UE). También puede que la última
    ingesta fallara y la API esté sirviendo las filas de la última que funcionó: `read_sources` convierte ese «error»
    en «partial». Así, una fuente que falla pero conserva filas de antes llega a la web como «partial», nunca como
    «error».
- No cuentan:
  - `partial` de `rsc` («Por revisar»): es una lista hecha a mano a la que le toca revisión
    ([0031](0031-programas-de-empresas-territorio-y-caducidad.md)), no un fallo de lectura;
  - `disabled` («Desactivada»): se apagó a propósito por configuración
    ([0034](0034-desactivar-fuentes-por-configuracion.md)).
- La barra lateral añade el número a la fecha de los datos: «Datos de hoy, 9:02 · 1 fuente con fallo» («2 fuentes con
  fallo» en plural). El aviso de sin conexión lo añade entre paréntesis.
- Inicio muestra un aviso con el mismo estilo que el de ingesta antigua: un icono, una etiqueta «1 fuente con fallo»
  y una frase que nombra las fuentes por su nombre corto, por ejemplo: «BOCM falló en la última carga: puede faltar
  alguna de sus convocatorias. Ver Fuentes». «Ver Fuentes» enlaza a `/fuentes`.
- Si la ingesta además lleva más de 36 h sin terminar bien, sale un solo aviso, el de ingesta antigua, que es el
  problema mayor. Ese aviso añade la frase de las fuentes con fallo.
- Las funciones son puras y tienen pruebas unitarias con el ejecutor de pruebas de Node (`npm test`, sin dependencias
  nuevas, también en CI). Hay además una prueba de extremo a extremo, `e2e/fuentes-con-fallo.spec.ts`, que cambia la
  respuesta de la API para poner una fuente en «error».

## Consecuencias
- Nadie trabaja en Inicio sin saber que a la lista le puede faltar una fuente. La barra lateral y Fuentes cuentan
  igual.
- Un día con una fuente parcial (por ejemplo, BOE con más de 3 días sin leer) también avisa, aunque falten pocas
  convocatorias. Se prefiere avisar de más a callar.
- Si la lista `rsc` fallara en una ingesta y conservara filas, `read_sources` la daría como «partial» y saldría como
  «Por revisar», sin contar como fallo. Hoy esa lista no lee ninguna web, así que no debería pasar.
- La frase dice «falló» tanto para un fallo total como para uno parcial. «No se pudo leer» no sería cierto en el caso
  parcial.
- `fmtFreshness` pasa de `model.ts` a `source-health.ts`. Así ese archivo solo importa tipos y Node lo ejecuta sin
  resolver el alias `@/`.

## Alternativas consideradas
- Avisar solo en Fuentes: era el comportamiento anterior, el que señaló la revisión.
- Bloquear el radar o esconder la lista mientras una fuente falle: las demás fuentes siguen siendo válidas y
  la API está hecha para que un fallo de una fuente no tumbe la web ([0011](0011-ingesta-diaria-sin-boton-de-recarga.md)).
- Contar como fallo solo `error`: dejaría fuera la fuente que falla pero conserva filas antiguas, que llega como
  «partial».
- Vitest para las pruebas unitarias ([0038](0038-pruebas-de-extremo-a-extremo-y-comprobaciones-tras-desplegar.md) lo
  dejó aplazado): habría añadido una dependencia para un solo archivo. Se usa el ejecutor de Node.
