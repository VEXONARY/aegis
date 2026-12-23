package com.aegis.mobile.pgdump

import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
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
}
