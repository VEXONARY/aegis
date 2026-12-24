package com.aegis.mobile.pgdump

import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DumpParamsValidationTest {
    private fun params(
        host: String = "db.example.invalid",
        port: Int = 5432,
        database: String = "app",
        user: String = "backup_user",
        sslmode: String = "require",
    ) = DumpParams(host, port, database, user, "test-only-password", sslmode)

    @Test
    fun acceptsSupportedEncryptionModes() {
        listOf("disable", "allow", "prefer", "require").forEach { mode ->
            assertNull(DumpParamsValidation.error(params(sslmode = mode)))
        }
    }

    @Test
    fun rejectsModesThatNeedAnUnconfiguredCertificateAuthority() {
        assertNotNull(DumpParamsValidation.error(params(sslmode = "verify-ca")))
        assertNotNull(DumpParamsValidation.error(params(sslmode = "verify-full")))
    }

    @Test
    fun rejectsUnknownSslModesAndInvalidPorts() {
        assertNotNull(DumpParamsValidation.error(params(sslmode = "anything")))
        assertNotNull(DumpParamsValidation.error(params(port = 0)))
        assertNotNull(DumpParamsValidation.error(params(port = 65536)))
    }

    @Test
    fun rejectsUrlsInHostField() {
        assertNotNull(DumpParamsValidation.error(params(host = "postgresql://db.example.invalid/app")))
    }

    @Test
    fun localConnectionCheckUsesTheSameCredentialsWithoutSavingData() {
        val value = params()
        val args = PgDumpArgs.connectionTest(value)
        assertTrue(args.contains("--schema-only"))
        assertTrue(args.contains("-f"))
        assertTrue(args.contains("/dev/null"))
        assertFalse(args.contains(value.password))
        assertTrue(PgDumpArgs.env(value).containsKey("PGPASSWORD"))
    }

    @Test
    fun parserRejectsInvalidNativeConnectionParameters() {
        assertTrue(DumpParamsInput.parse(mapOf(
            "host" to "db.example.invalid",
            "port" to 5432,
            "database" to "app",
            "user" to "backup_user",
        )).host.isNotBlank())
        try {
            DumpParamsInput.parse(mapOf("host" to "db.example.invalid", "port" to "5432"))
            throw AssertionError("A string port should be rejected")
        } catch (expected: IllegalArgumentException) {
            assertTrue(expected.message.orEmpty().contains("número entero"))
        }
    }
}
