# Entorno de compilación cruzada: NDK r27d (Linux) + herramientas para
# compilar zlib, OpenSSL 3 y PostgreSQL 18 como binarios Android.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl unzip bzip2 xz-utils make perl file bison flex pkg-config \
 && rm -rf /var/lib/apt/lists/*

# NDK r27d (la última r27), verificado por SHA-1 publicado por Google.
ARG NDK_VERSION=r27d
ARG NDK_SHA1=22105e410cf29afcf163760cc95522b9fb981121
RUN curl -fsSL -o /tmp/ndk.zip "https://dl.google.com/android/repository/android-ndk-${NDK_VERSION}-linux.zip" \
 && echo "${NDK_SHA1}  /tmp/ndk.zip" | sha1sum -c - \
 && unzip -q /tmp/ndk.zip -d /opt \
 && mv /opt/android-ndk-${NDK_VERSION} /opt/ndk \
 && rm /tmp/ndk.zip

ENV NDK=/opt/ndk
ENV TOOLCHAIN=/opt/ndk/toolchains/llvm/prebuilt/linux-x86_64
ENV PATH=/opt/ndk/toolchains/llvm/prebuilt/linux-x86_64/bin:$PATH

COPY build.sh /usr/local/bin/build.sh
RUN chmod +x /usr/local/bin/build.sh
WORKDIR /work
