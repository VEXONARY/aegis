# Bienvenida con el logo animado

Fecha: 2026-12-17 · Estado: aprobado

## Intención

Que la app no aterrice directamente en un formulario: al abrirla sin sesión
se construye el logo de Aegis y aparecen dos botones, «Iniciar sesión» y
«Crear cuenta».

## Enfoques considerados

- Mostrarla solo la primera vez que se abre la app en el teléfono:
  descartado; obliga a guardar una marca y, tras cerrar sesión, se saltaría.
- **Mostrarla siempre que no haya sesión (elegido):** al abrir la app sin
  sesión y al cerrar sesión, como hacen la mayoría de apps.

## Diseño

- Nueva ruta `welcome`. `index` y la protección de las pestañas redirigen
  ahí cuando no hay sesión; con sesión se va directo a las bases.
- Animación (~1,5 s) con piezas del logo, que es una imagen: el brillo se
  enciende, el símbolo aparece girando y creciendo, la palabra «Aegis» sube.
  Después suben los botones. Tocar la pantalla la termina al instante.
- La animación se reproduce una vez por arranque de la app; al volver con la
  flecha desde entrar o crear cuenta el logo ya está armado.
- Botones: «Iniciar sesión» (principal) lleva a `login` y «Crear cuenta»
  (secundario) lleva a `register`. Entrar gana la flecha de volver.
- Se usa la API `Animated` de React Native: sin dependencias nuevas.

## No objetivos

Sin cambios en backend ni en las pantallas de hoja inferior.
