-- Aegis ya no usa correo para alta, verificación ni recuperación de cuentas.
-- Se eliminan únicamente tablas temporales de códigos y bloqueos. Las cuentas,
-- sus nombres de usuario, contraseñas y sesiones permanecen intactas.
DROP TABLE IF EXISTS identity.email_verifications;
DROP TABLE IF EXISTS identity.password_resets;
DROP TABLE IF EXISTS identity.password_reset_requests;
