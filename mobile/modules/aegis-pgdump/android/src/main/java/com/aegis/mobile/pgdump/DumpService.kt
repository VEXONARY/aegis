package com.aegis.mobile.pgdump

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread

/**
 * Servicio en primer plano (tipo dataSync) para que la copia siga con la pantalla apagada.
 * Los parámetros (con la contraseña) no viajan en el Intent: se guardan en [jobs] por id.
 */
class DumpService : Service() {
    class Job(val params: DumpParams, val outFile: File, val onDone: (DumpResult) -> Unit)

    companion object {
        private const val CHANNEL_ID = "copias"
        private const val NOTIFICATION_ID = 4210
        private const val EXTRA_ID = "requestId"
        private val jobs = ConcurrentHashMap<String, Job>()
        private val retainedOutputPaths = ConcurrentHashMap.newKeySet<String>()
        private val nextId = AtomicInteger()
        private val running = AtomicInteger()

        fun start(context: Context, job: Job) {
            cleanupStaleDumpFiles(context)
            val id = "dump-${nextId.incrementAndGet()}"
            val outputPath = job.outFile.absolutePath
            retainedOutputPaths.add(outputPath)
            jobs[id] = job
            try {
                context.startForegroundService(
                    Intent(context, DumpService::class.java).putExtra(EXTRA_ID, id)
                )
            } catch (e: Exception) {
                jobs.remove(id)
                retainedOutputPaths.remove(outputPath)
                throw e
            }
        }

        private fun cleanupStaleDumpFiles(context: Context) {
            val oldestAllowed = System.currentTimeMillis() - 7L * 24 * 60 * 60 * 1000
            val directories = listOfNotNull(context.getExternalFilesDir(null), context.filesDir).distinct()
            directories.forEach { directory ->
                directory.listFiles()?.forEach { file ->
                    val isAegisDump = file.name.matches(Regex("[a-z0-9][a-z0-9_-]*_\\d+\\.dump"))
                    if (file.isFile && isAegisDump && file.lastModified() < oldestAllowed &&
                        file.absolutePath !in retainedOutputPaths
                    ) {
                        file.delete()
                    }
                }
            }
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    /** Copias en curso, para cancelarlas si el sistema destruye el servicio. */
    private val active = ConcurrentHashMap.newKeySet<PgDumpRunner>()

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // Se saca el trabajo antes de nada: así la contraseña no se queda en el registro si algo falla.
        val job = intent?.getStringExtra(EXTRA_ID)?.let { jobs.remove(it) }
        try {
            ServiceCompat.startForeground(
                this, NOTIFICATION_ID, notification(),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC,
            )
        } catch (t: Throwable) {
            job?.let {
                it.outFile.delete()
                settle(it, DumpResult(false, 0, 0.0, it.outFile.absolutePath,
                    "Android no dejó iniciar la copia en primer plano: ${t.javaClass.simpleName}"))
            }
            if (running.get() == 0) stopSelf()
            return START_NOT_STICKY
        }
        if (job == null) {
            if (running.get() == 0) stopSelf()
            return START_NOT_STICKY
        }
        running.incrementAndGet()
        thread(name = "pg_dump") {
            var result: DumpResult? = null
            val binary = File(applicationInfo.nativeLibraryDir, "libpg_dump.so")
            val runner = PgDumpRunner(binary, job.outFile, extraEnv = mapOf("HOME" to filesDir.absolutePath))
            active.add(runner)
            try {
                result = runner.run(job.params)
            } catch (t: Throwable) {
                job.outFile.delete()
                result = DumpResult(false, 0, 0.0, job.outFile.absolutePath,
                    "Error inesperado: ${t.javaClass.simpleName}")
            } finally {
                active.remove(runner)
                settle(job, result ?: DumpResult(false, 0, 0.0, job.outFile.absolutePath, "Copia interrumpida."))
                if (running.decrementAndGet() == 0) {
                    ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
                    stopSelf()
                }
            }
        }
        return START_NOT_STICKY
    }

    /** Llama a onDone sin dejar escapar nada: la promesa siempre se resuelve una vez. */
    private fun settle(job: Job, result: DumpResult) {
        try {
            job.onDone(result)
        } catch (_: Throwable) {
        } finally {
            retainedOutputPaths.remove(job.outFile.absolutePath)
        }
    }

    override fun onDestroy() {
        // Si el sistema para el servicio a medias: mata pg_dump; run() borra el parcial y resuelve.
        active.forEach { it.cancel() }
        super.onDestroy()
    }

    private fun notification(): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "Copias", NotificationManager.IMPORTANCE_LOW)
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("Aegis")
            .setContentText("Aegis está copiando tu base")
            .setSmallIcon(android.R.drawable.stat_sys_upload)
            .setOngoing(true)
            .build()
    }
}
