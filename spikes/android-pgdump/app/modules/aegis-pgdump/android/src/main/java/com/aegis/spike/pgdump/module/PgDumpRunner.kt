package com.aegis.spike.pgdump.module

import java.io.File
import kotlin.concurrent.thread

data class DumpResult(
    val ok: Boolean,
    val bytes: Long,
    val seconds: Double,
    val path: String,
    val error: String?,
)

/**
 * Ejecuta pg_dump con [ProcessBuilder]. La contraseña solo viaja en el entorno del hijo.
 * [launcher] se antepone al binario; vacío en Android, `cmd /c` en las pruebas de Windows.
 */
class PgDumpRunner(
    private val binary: File,
    private val outFile: File,
    private val launcher: List<String> = emptyList(),
    private val extraEnv: Map<String, String> = emptyMap(),
) {
    @Volatile private var process: Process? = null
    @Volatile private var cancelled = false

    fun run(p: DumpParams): DumpResult {
        val start = System.nanoTime()
        fun seconds() = (System.nanoTime() - start) / 1e9
        fun fail(message: String): DumpResult {
            outFile.delete()
            return DumpResult(false, 0, seconds(), outFile.absolutePath, PgDumpErrors.friendly(message, p.password))
        }
        return try {
            outFile.parentFile?.mkdirs()
            val cmd = launcher + binary.absolutePath + PgDumpArgs.build(p, outFile.absolutePath)
            val pb = ProcessBuilder(cmd).redirectErrorStream(true)
            pb.environment().putAll(PgDumpArgs.env(p))
            pb.environment().putAll(extraEnv)
            val proc = pb.start()
            process = proc
            if (cancelled) proc.destroy()
            proc.outputStream.close()
            // Con -f pg_dump no escribe a stdout: lo leído es stderr. Se lee en otro hilo para
            // que waitFor() no dependa de que se cierre la tubería (nietos que la heredan).
            val output = StringBuilder()
            val reader = thread(name = "pg_dump-stderr", isDaemon = true) {
                try {
                    proc.inputStream.bufferedReader().forEachLine { line ->
                        synchronized(output) { if (output.length < MAX_OUTPUT) output.appendLine(line) }
                    }
                } catch (_: Throwable) {
                }
            }
            val code = proc.waitFor()
            reader.join(2_000)
            process = null
            val text = synchronized(output) { output.toString() }
            when {
                cancelled -> fail("Copia cancelada.")
                code == 0 && outFile.exists() ->
                    DumpResult(true, outFile.length(), seconds(), outFile.absolutePath, null)
                else -> fail(text)
            }
        } catch (t: Throwable) {
            process?.destroy()
            process = null
            fail(t.toString())
        }
    }

    /** Mata el proceso en curso (si lo hay); run() devuelve un fallo y borra el parcial. */
    fun cancel() {
        cancelled = true
        process?.destroy()
    }

    private companion object {
        const val MAX_OUTPUT = 64 * 1024
    }
}
