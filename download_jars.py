#!/usr/bin/env python3
"""Download the two JARs this demo needs into ./jars (standard library only, no Docker).

1. GlueOpenLineageSpark-1.0.jar: AWS's OpenLineage build, read out of the public
   EMR on EKS image on ECR Public. It is not on Maven Central.
2. AWS SDK for Java v2 bundle, from Maven Central.
"""
import hashlib
import json
import shutil
import tarfile
import urllib.request as request
from pathlib import Path

REGISTRY = "https://public.ecr.aws"
REPO = "emr-on-eks/spark/emr-spark-8.2.0"
TAG = "20261207-arm64"
ARCH = "arm64"  # the JAR is Java bytecode, so it also works on x86 machines
LINEAGE_JAR = "GlueOpenLineageSpark-1.0.jar"
LINEAGE_SHA256 = "2e14bc01dc2c5ab0f476aecb911c13830229ca63144e99083760636aeec68aff"

SDK_VERSION = "2.55.8"
SDK_JAR = f"bundle-{SDK_VERSION}.jar"
SDK_URL = f"https://repo1.maven.org/maven2/software/amazon/awssdk/bundle/{SDK_VERSION}/{SDK_JAR}"

JARS = Path(__file__).resolve().parent / "jars"
ACCEPT = ", ".join([
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.docker.distribution.manifest.v2+json",
])


class DropAuthOnRedirect(request.HTTPRedirectHandler):
    """Layer downloads redirect to a CDN that must not receive the registry token."""

    def redirect_request(self, *args):
        new = super().redirect_request(*args)
        if new:
            new.headers.pop("Authorization", None)
        return new


def registry_get(path):
    token_url = f"{REGISTRY}/token/?scope=repository:{REPO}:pull&service=public.ecr.aws"
    token = json.load(request.urlopen(token_url, timeout=30))["token"]
    req = request.Request(
        f"{REGISTRY}/v2/{REPO}/{path}",
        headers={"Authorization": f"Bearer {token}", "Accept": ACCEPT},
    )
    return request.build_opener(DropAuthOnRedirect).open(req, timeout=120)


def save(source, dest):
    part = dest.with_name(dest.name + ".part")
    with open(part, "wb") as out:
        shutil.copyfileobj(source, out, 1024 * 1024)
    return part


def download_lineage_jar(dest):
    manifest = json.load(registry_get(f"manifests/{TAG}"))
    if "manifests" in manifest:
        digest = next(m["digest"] for m in manifest["manifests"] if m["platform"]["architecture"] == ARCH)
        manifest = json.load(registry_get(f"manifests/{digest}"))

    for number, layer in enumerate(manifest["layers"], 1):
        print(f"  searching layer {number}/{len(manifest['layers'])} ({layer['size'] / 1e6:.0f} MB)")
        with registry_get(f"blobs/{layer['digest']}") as blob, tarfile.open(fileobj=blob, mode="r|*") as tar:
            for member in tar:
                if member.isfile() and member.name.endswith("/" + LINEAGE_JAR):
                    part = save(tar.extractfile(member), dest)
                    actual = hashlib.sha256(part.read_bytes()).hexdigest()
                    if actual != LINEAGE_SHA256:
                        part.unlink()
                        raise SystemExit(f"Checksum mismatch for {LINEAGE_JAR}: {actual}")
                    part.rename(dest)
                    return
    raise SystemExit(f"{LINEAGE_JAR} not found in {REPO}:{TAG}")


def main():
    JARS.mkdir(exist_ok=True)

    lineage = JARS / LINEAGE_JAR
    if not lineage.exists():
        print(f"Getting {LINEAGE_JAR} from {REPO}:{TAG}")
        download_lineage_jar(lineage)

    sdk = JARS / SDK_JAR
    if not sdk.exists():
        print(f"Getting {SDK_JAR} from Maven Central (about 700 MB)")
        with request.urlopen(SDK_URL, timeout=120) as response:
            save(response, sdk).rename(sdk)

    print(f"JARs ready in {JARS}")


if __name__ == "__main__":
    main()
