package com.aegis.spike.pgdump.module

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test

class PgDumpArgsTest {
    @Test fun argumentosNoIncluyenLaContrasena() {
        val p = DumpParams("100.64.1.2", 5432, "app", "walter", "S3creta!x", "disable")
        val args = PgDumpArgs.build(p, "/x/a.dump")
        assertEquals(listOf("-Fc", "--no-password", "-h", "100.64.1.2", "-p", "5432",
            "-U", "walter", "-d", "app", "-f", "/x/a.dump"), args)
        assertFalse(args.any { it.contains("S3creta!x") })
    }

    @Test fun entornoLlevaContrasenaSslYTimeout() {
        val env = PgDumpArgs.env(DumpParams("h", 5432, "d", "u", "pw", "require"))
        assertEquals("pw", env["PGPASSWORD"]); assertEquals("require", env["PGSSLMODE"])
        assertEquals("10", env["PGCONNECT_TIMEOUT"])
    }

    @Test fun errorRedactaLaContrasena() {
        assertFalse(PgDumpErrors.friendly("FATAL: password pw123 failed", "pw123").contains("pw123"))
    }

    @Test fun versionMasNueva() {
        assertEquals("Tu base usa una versión de PostgreSQL más nueva que este pg_dump.",
            PgDumpErrors.friendly("pg_dump: error: aborting because of server version mismatch", "x"))
    }
}
