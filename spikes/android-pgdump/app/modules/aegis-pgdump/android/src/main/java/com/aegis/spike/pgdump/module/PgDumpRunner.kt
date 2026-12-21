package com.aegis.spike.pgdump.module

import java.io.File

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
    fun run(p: DumpParams): DumpResult {
        val start = System.nanoTime()
        fun seconds() = (System.nanoTime() - start) / 1e9
        outFile.parentFile?.mkdirs()
        val cmd = launcher + binary.absolutePath + PgDumpArgs.build(p, outFile.absolutePath)
        return try {
            val pb = ProcessBuilder(cmd).redirectErrorStream(true)
            pb.environment().putAll(PgDumpArgs.env(p))
            pb.environment().putAll(extraEnv)
            val proc = pb.start()
            proc.outputStream.close()
            // Con -f pg_dump no escribe a stdout: lo leído es stderr.
            val output = proc.inputStream.bufferedReader().readText()
            val code = proc.waitFor()
            if (code == 0 && outFile.exists()) {
                DumpResult(true, outFile.length(), seconds(), outFile.absolutePath, null)
            } else {
                outFile.delete()
                DumpResult(false, 0, seconds(), outFile.absolutePath, PgDumpErrors.friendly(output, p.password))
            }
        } catch (e: Exception) {
            outFile.delete()
            DumpResult(false, 0, seconds(), outFile.absolutePath, PgDumpErrors.friendly(e.toString(), p.password))
        }
    }
}
