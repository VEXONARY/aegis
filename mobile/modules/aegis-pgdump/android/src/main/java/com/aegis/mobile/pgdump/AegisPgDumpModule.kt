package com.aegis.mobile.pgdump

import expo.modules.kotlin.Promise
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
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
            val rawPort = params["port"]
            if (rawPort != null && rawPort !is Number) {
                promise.reject("ERR_PARAMS", "El puerto debe ser un número entero.", null)
                return@AsyncFunction
            }
            val portValue = (rawPort as? Number)?.toDouble() ?: 5432.0
            if (!portValue.isFinite() || portValue % 1.0 != 0.0 || portValue !in 1.0..65535.0) {
                promise.reject("ERR_PARAMS", "El puerto debe estar entre 1 y 65535.", null)
                return@AsyncFunction
            }
            val rawSslMode = params["sslmode"]
            if (rawSslMode != null && rawSslMode !is String) {
                promise.reject("ERR_PARAMS", "El modo SSL no es válido.", null)
                return@AsyncFunction
            }
            val p = DumpParams(
                host = params["host"] as? String ?: "",
                port = portValue.toInt(),
                database = params["database"] as? String ?: "",
                user = params["user"] as? String ?: "",
                password = params["password"] as? String ?: "",
                sslmode = (rawSslMode as? String)?.lowercase() ?: "prefer",
            )
            DumpParamsValidation.error(p)?.let { message ->
                promise.reject("ERR_PARAMS", message, null)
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

        AsyncFunction("upload") { url: String, filePath: String, accessToken: String, pgDumpVersion: String, promise: Promise ->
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
