package com.aegis.spike.pgdump.module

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
