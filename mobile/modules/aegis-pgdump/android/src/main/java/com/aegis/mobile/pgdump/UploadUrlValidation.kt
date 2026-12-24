package com.aegis.mobile.pgdump

import java.net.URI

object UploadUrlValidation {
    fun error(value: String, allowHttp: Boolean): String? {
        val uri = try {
            URI(value)
        } catch (_: Exception) {
            return "invalid"
        }
        val schemeAllowed = uri.scheme == "https" || (allowHttp && uri.scheme == "http")
        if (!schemeAllowed || uri.host.isNullOrBlank() || uri.rawUserInfo != null
            || uri.rawQuery != null || uri.rawFragment != null) return "invalid"
        return null
    }
}
