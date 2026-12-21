package com.aegis.spike.pgdump.module

import expo.modules.kotlin.Promise
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import kotlin.concurrent.thread

class AegisPgDumpModule : Module() {
    private val context
        get() = appContext.reactContext?.applicationContext
            ?: throw IllegalStateException("Sin contexto de Android")

    override fun definition() = ModuleDefinition {
        Name("AegisPgDump")

        AsyncFunction("version") { promise: Promise ->
            val binary = File(context.applicationInfo.nativeLibraryDir, "libpg_dump.so")
            thread(name = "pg_dump-version") {
                try {
                    val proc = ProcessBuilder(binary.absolutePath, "--version")
                        .redirectErrorStream(true).start()
                    val text = proc.inputStream.bufferedReader().readText().trim()
                    val code = proc.waitFor()
                    if (code == 0) promise.resolve(text)
                    else promise.reject("ERR_PGDUMP", "pg_dump --version salió con $code: $text", null)
                } catch (e: Exception) {
                    promise.reject("ERR_PGDUMP", "No se pudo ejecutar ${binary.absolutePath}: $e", e)
                }
            }
        }

        AsyncFunction("dump") { params: Map<String, Any?>, fileName: String, promise: Promise ->
            if (fileName.isBlank() || File(fileName).name != fileName || fileName.startsWith(".")) {
                promise.reject("ERR_FILENAME", "Nombre de archivo no válido", null)
                return@AsyncFunction
            }
            val p = DumpParams(
                host = params["host"] as? String ?: "",
                port = (params["port"] as? Number)?.toInt() ?: 5432,
                database = params["database"] as? String ?: "",
                user = params["user"] as? String ?: "",
                password = params["password"] as? String ?: "",
                sslmode = if (params["sslmode"] == "require") "require" else "disable",
            )
            val dir = context.getExternalFilesDir(null) ?: context.filesDir
            try {
                DumpService.start(context, DumpService.Job(p, File(dir, fileName)) { r ->
                    promise.resolve(
                        mapOf(
                            "ok" to r.ok,
                            "bytes" to r.bytes.toDouble(),
                            "seconds" to r.seconds,
                            "path" to r.path,
                            "error" to r.error,
                        )
                    )
                })
            } catch (e: Exception) {
                promise.reject("ERR_SERVICE", "No se pudo iniciar el servicio de copia: $e", e)
            }
        }
    }
}
