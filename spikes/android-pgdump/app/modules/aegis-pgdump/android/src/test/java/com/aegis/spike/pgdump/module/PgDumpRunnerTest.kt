package com.aegis.spike.pgdump.module

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class PgDumpRunnerTest {
    @get:Rule val tmp = TemporaryFolder()

    private val isWindows = System.getProperty("os.name").orEmpty().lowercase().contains("win")
    private val params = DumpParams("h", 5432, "d", "u", "pw123", "disable")

    /**
     * Ejecutable falso: escribe "parcial" en [out], imprime [stderr] y sale con [exitCode].
     * En Windows es un .bat lanzado con `cmd /c`; en Unix un script `#!/bin/sh`.
     */
    private fun fake(out: File, stderr: String, exitCode: Int): Pair<File, List<String>> =
        if (isWindows) {
            val f = tmp.newFile("fake.bat")
            f.writeText("@echo off\r\necho parcial> \"${out.absolutePath}\"\r\necho $stderr 1>&2\r\nexit /b $exitCode\r\n")
            f to listOf("cmd", "/c")
        } else {
            val f = tmp.newFile("fake.sh")
            f.writeText("#!/bin/sh\necho parcial > '${out.absolutePath}'\necho '$stderr' >&2\nexit $exitCode\n")
            f.setExecutable(true)
            f to emptyList()
        }

    @Test fun fallidoBorraElParcial() {
        val out = File(tmp.root, "a.dump")
        val (bin, launcher) = fake(out, "pg_dump: error: password pw123 rechazada", 1)
        val r = PgDumpRunner(bin, out, launcher).run(params)
        assertFalse(r.ok)
        assertFalse(out.exists())
        assertEquals(0L, r.bytes)
        assertFalse(r.error!!.contains("pw123"))
        assertTrue(r.error!!, r.error!!.contains("password *** rechazada"))
    }

    @Test fun exitosoConservaElArchivo() {
        val out = File(tmp.root, "b.dump")
        val (bin, launcher) = fake(out, "aviso", 0)
        val r = PgDumpRunner(bin, out, launcher).run(params)
        assertTrue(r.ok)
        assertTrue(out.exists())
        assertTrue(r.bytes > 0)
        assertEquals(null, r.error)
        assertEquals(out.absolutePath, r.path)
    }
}
