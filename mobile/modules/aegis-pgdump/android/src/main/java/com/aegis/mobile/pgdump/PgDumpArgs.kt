package com.aegis.mobile.pgdump

/** Espejo del tipo `DumpParams` de `index.ts`. */
data class DumpParams(
    val host: String,
    val port: Int,
    val database: String,
    val user: String,
    val password: String,
    val sslmode: String,
) {
    // La contraseña nunca aparece en toString() (logs, excepciones).
    override fun toString() = "DumpParams(host=$host, port=$port, database=$database, user=$user, sslmode=$sslmode)"
}

object DumpParamsValidation {
    private val supportedSslModes = setOf("disable", "allow", "prefer", "require")

    /** Rechaza entradas incoherentes antes de invocar libpq. */
    fun error(p: DumpParams): String? {
        if (p.host.isBlank() || p.host != p.host.trim() || p.host.any { it.isWhitespace() || it.code < 0x20 || it.code == 0x7f }) {
            return "La dirección del servidor no es válida."
        }
        if (p.host.contains("://") || p.host.contains('/') || p.host.contains('\\')) {
            return "Indica un nombre de host o una dirección IP, sin URL ni ruta."
        }
        if (p.port !in 1..65535) return "El puerto debe estar entre 1 y 65535."
        if (p.database.isBlank() || p.database.any { it.code < 0x20 || it.code == 0x7f }) {
            return "El nombre de la base de datos no es válido."
        }
        if (p.user.isBlank() || p.user.any { it.code < 0x20 || it.code == 0x7f }) {
            return "El usuario de PostgreSQL no es válido."
        }
        if (p.sslmode !in supportedSslModes) {
            return "El modo SSL elegido no está disponible en este Android."
        }
        return null
    }
}

object PgDumpArgs {
    /** Argumentos de pg_dump. La contraseña no va aquí: solo en [env]. */
    fun build(p: DumpParams, outPath: String): List<String> = listOf(
        "-Fc", "--no-password",
        "-h", p.host,
        "-p", p.port.toString(),
        "-U", p.user,
        "-d", p.database,
        "-f", outPath,
    )

    fun env(p: DumpParams): Map<String, String> = mapOf(
        "PGPASSWORD" to p.password,
        "PGSSLMODE" to p.sslmode,
        "PGCONNECT_TIMEOUT" to "10",
    )
}

object PgDumpErrors {
    fun friendly(stderr: String, password: String): String {
        val redacted = if (password.isEmpty()) stderr else stderr.replace(password, "***")
        if (redacted.contains("server version mismatch")) {
            return "Tu base usa una versión de PostgreSQL más nueva que este pg_dump."
        }
        return redacted.lineSequence().map { it.trim() }.lastOrNull { it.isNotEmpty() }
            ?: "pg_dump terminó con un error sin mensaje."
    }
}
