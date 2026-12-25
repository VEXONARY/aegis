package com.aegis.mobile.pgdump

import expo.modules.kotlin.Promise
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit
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

        AsyncFunction("testConnection") { params: Map<String, Any?>, promise: Promise ->
            val p = try {
                DumpParamsInput.parse(params)
            } catch (error: IllegalArgumentException) {
                promise.reject("ERR_PARAMS", error.message ?: "Los datos de conexión no son válidos.", null)
                return@AsyncFunction
            }
            thread(name = "pg_dump-test-connection") {
                val startedAt = System.nanoTime()
                var process: Process? = null
                val output = StringBuilder()
                try {
                    val binary = File(context.applicationInfo.nativeLibraryDir, "libpg_dump.so")
                    val builder = ProcessBuilder(listOf(binary.absolutePath) + PgDumpArgs.connectionTest(p))
                        .redirectErrorStream(true)
                    builder.environment().putAll(PgDumpArgs.env(p))
                    builder.environment()["HOME"] = context.filesDir.absolutePath
                    val child = builder.start()
                    process = child
                    child.outputStream.close()
                    val reader = thread(name = "pg_dump-test-output", isDaemon = true) {
                        try {
                            child.inputStream.bufferedReader().forEachLine { line ->
                                synchronized(output) { if (output.length < 64 * 1024) output.appendLine(line) }
                            }
                        } catch (_: Throwable) {
                        }
                    }
                    val completed = child.waitFor(15, TimeUnit.SECONDS)
                    if (!completed) {
                        child.destroyForcibly()
                        reader.join(1_000)
                        promise.resolve(mapOf(
                            "ok" to false,
                            "latency_ms" to ((System.nanoTime() - startedAt) / 1_000_000L),
                            "detail" to "La conexión agotó el tiempo de espera de 15 segundos.",
                        ))
                        return@thread
                    }
                    reader.join(2_000)
                    val detail = synchronized(output) { output.toString() }
                    val ok = child.exitValue() == 0
                    promise.resolve(mapOf(
                        "ok" to ok,
                        "latency_ms" to ((System.nanoTime() - startedAt) / 1_000_000L),
                        "detail" to if (ok) "Conexión verificada desde este Android." else PgDumpErrors.friendly(detail, p.password),
                    ))
                } catch (_: Exception) {
                    promise.resolve(mapOf(
                        "ok" to false,
                        "latency_ms" to ((System.nanoTime() - startedAt) / 1_000_000L),
                        "detail" to "No se pudo probar la conexión desde este Android.",
                    ))
                } finally {
                    process?.destroy()
                }
            }
        }

        AsyncFunction("dump") { params: Map<String, Any?>, fileName: String, promise: Promise ->
            if (fileName.isBlank() || File(fileName).name != fileName || fileName.startsWith(".")) {
                promise.reject("ERR_FILENAME", "Nombre de archivo no válido", null)
                return@AsyncFunction
            }
            val p = try {
                DumpParamsInput.parse(params)
            } catch (error: IllegalArgumentException) {
                promise.reject("ERR_PARAMS", error.message ?: "Los datos de conexión no son válidos.", null)
                return@AsyncFunction
            }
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

        AsyncFunction("upload") { url: String, filePath: String, accessToken: String, pgDumpVersion: String, idempotencyKey: String, promise: Promise ->
            thread(name = "aegis-backup-upload") {
                var connection: HttpURLConnection? = null
                try {
                    val target = URL(url)
                    val allowHttp = context.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0
                    if (UploadUrlValidation.error(url, allowHttp) != null) {
                        promise.reject("ERR_UPLOAD_URL", "La dirección de subida no es válida o no usa HTTPS.", null)
                        return@thread
                    }
                    val file = File(filePath).canonicalFile
                    val allowedDirectories = listOfNotNull(context.getExternalFilesDir(null), context.filesDir)
                        .map { it.canonicalFile.path + File.separator }
                    if (!file.isFile || file.length() <= 0 || allowedDirectories.none { file.path.startsWith(it) }) {
                        promise.reject("ERR_UPLOAD_FILE", "El archivo de copia no está disponible en el almacenamiento privado de Aegis.", null)
                        return@thread
                    }
                    val uploadConnection = target.openConnection() as HttpURLConnection
                    connection = uploadConnection
                    uploadConnection.instanceFollowRedirects = false
                    uploadConnection.connectTimeout = 15_000
                    uploadConnection.readTimeout = 120_000
                    uploadConnection.requestMethod = "POST"
                    uploadConnection.doOutput = true
                    uploadConnection.useCaches = false
                    uploadConnection.setRequestProperty("Authorization", "Bearer $accessToken")
                    uploadConnection.setRequestProperty("Content-Type", "application/octet-stream")
                    uploadConnection.setRequestProperty("X-Pg-Dump-Version", pgDumpVersion)
                    uploadConnection.setRequestProperty("Idempotency-Key", idempotencyKey)
                    uploadConnection.setFixedLengthStreamingMode(file.length())
                    file.inputStream().buffered().use { input ->
                        uploadConnection.outputStream.buffered().use { output -> input.copyTo(output) }
                    }
                    val status = uploadConnection.responseCode
                    val responseStream = if (status in 200..299) uploadConnection.inputStream else uploadConnection.errorStream
                    val body = responseStream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
                    promise.resolve(mapOf("status" to status, "body" to body))
                } catch (_: Exception) {
                    promise.reject("ERR_UPLOAD", "No se pudo subir la copia al servidor configurado.", null)
                } finally {
                    connection?.disconnect()
                }
            }
        }
    }
}
