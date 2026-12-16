/**
 * Correo de la cuenta que está confirmando su dirección.
 *
 * Vive solo en memoria para no ponerlo en la URL (en la web quedaría en el
 * historial del navegador). Si se pierde, la pantalla del código lo pide.
 */
let pendingEmail = '';

export function setPendingEmail(email: string) {
  pendingEmail = email.trim().toLowerCase();
}

export function getPendingEmail() {
  return pendingEmail;
}

export function clearPendingEmail() {
  pendingEmail = '';
}
