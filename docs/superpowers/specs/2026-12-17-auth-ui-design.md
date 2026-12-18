# Pantallas de acceso con hoja inferior

Fecha: 2026-12-17 · Estado: aprobado

## Intención

Las pantallas de acceso de la app (entrar, crear cuenta, confirmar correo,
olvidé mi contraseña y restablecer) se ven distintas entre sí y cargan
mucho texto. Se quiere un aspecto minimalista y coherente que conserve el
logo de Aegis con su brillo.

## Enfoques considerados

- A · Tarjeta unificada, B · Sin tarjeta, C · Marca centrada: descartados
  por el usuario.
- D · Línea fina y F · Un dato por paso: descartados.
- **E · Hoja inferior (elegido):** el logo con su brillo ocupa la parte de
  arriba y el formulario va en un panel redondeado que sube desde abajo.
  Queda cerca del pulgar y se comporta bien con el teclado abierto.

## Diseño

- Componente común `AuthSheet`: zona del logo (símbolo con brillo y
  tipografía) y una hoja con barra superior, título corto, una línea de
  ayuda opcional, el contenido y como mucho un enlace al pie.
- El logo se encoge cuando la pantalla tiene muchos campos (crear cuenta)
  o el teclado está abierto.
- En pantallas anchas (web) la hoja se centra con ancho máximo y esquinas
  redondeadas por completo.
- Componente `CodeBoxes`: el código de 6 números en casillas; se envía solo
  al completar el sexto número. Acepta pegar y el autocompletado del código
  del sistema.
- Errores: si es de un campo, debajo de ese campo; si es general, aviso
  arriba del botón.
- Entrar: correo, contraseña, botón «Entrar», enlaces «¿La olvidaste?» y
  «Crear cuenta». La verificación en dos pasos aparece dentro de la hoja.
  Se quita «Tu información viaja cifrada».
- Confirmar correo y restablecer (paso 1): casillas de código y cuenta
  atrás para pedir otro. Restablecer (paso 2): «Código correcto»,
  contraseña nueva y requisitos en línea.

## No objetivos

- Sin cambios en el backend, los endpoints, los textos de seguridad ni el
  flujo en dos pasos del restablecimiento.
- Sin cambios en el resto de pantallas de la app.

## Queda a criterio de quien lo construya

Tamaños exactos, espaciados y animaciones, siempre con los colores y
radios de `mobile/theme.ts`.
