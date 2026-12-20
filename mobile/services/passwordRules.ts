/** Reglas de contraseña nueva; las mismas que exige el servidor al registrarse y al restablecerla. */
export const MIN_PASSWORD_LENGTH = 12;

export type PasswordChecks = {
  length: boolean;
  lower: boolean;
  upper: boolean;
  digit: boolean;
  special: boolean;
};

export function passwordChecks(password: string): PasswordChecks {
  return {
    length: password.length >= MIN_PASSWORD_LENGTH,
    lower: /\p{Ll}/u.test(password),
    upper: /\p{Lu}/u.test(password),
    digit: /\p{Nd}/u.test(password),
    // Cualquier signo que no sea letra, número ni espacio: - _ . ! @ # …
    special: /[^\p{L}\p{N}\s]/u.test(password),
  };
}

export function passwordIsStrong(password: string): boolean {
  return Object.values(passwordChecks(password)).every(Boolean);
}
