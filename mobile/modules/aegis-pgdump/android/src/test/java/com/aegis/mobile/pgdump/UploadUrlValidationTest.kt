package com.aegis.mobile.pgdump

import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class UploadUrlValidationTest {
    @Test
    fun requiresHttpsOutsideDebugBuilds() {
        assertNull(UploadUrlValidation.error("https://aegis.example/api/upload", false))
        assertNotNull(UploadUrlValidation.error("http://aegis.example/api/upload", false))
        assertNull(UploadUrlValidation.error("http://127.0.0.1:8080/api/upload", true))
    }

    @Test
    fun rejectsCredentialsQueryAndFragment() {
        assertNotNull(UploadUrlValidation.error("https://user@aegis.example/api", false))
        assertNotNull(UploadUrlValidation.error("https://aegis.example/api?token=secret", false))
        assertNotNull(UploadUrlValidation.error("https://aegis.example/api#fragment", false))
    }
}
