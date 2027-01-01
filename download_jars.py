#!/usr/bin/env python3
"""Download the three JARs used by run.sh into ./jars (standard library only, no Docker).

    python3 download_jars.py

From AWS's public EMR on EKS image on ECR Public (not on Maven Central):
  GlueOpenLineageSpark-1.0.jar   lineage
  dq-core-2.1.0.jar              data quality

From Maven Central:
  bundle-2.55.8.jar              AWS SDK for Java v2, the version in that image

Files that already exist are skipped.
"""
import hashlib
import json
import tarfile
import urllib.request as request
from pathlib import Path

REGISTRY = "https://public.ecr.aws"
REPO = "emr-on-eks/spark/emr-spark-8.2.0"
TAG = "20261207-arm64"
ARCH = "arm64"  # the JARs are Java bytecode, so they also work on x86 machines
IMAGE_JARS = {  # path inside the image -> sha256
    "usr/share/aws/glue-openlineage-spark/lib/GlueOpenLineageSpark-1.0.jar":
        "2e14bc01dc2c5ab0f476aecb911c13830229ca63144e99083760636aeec68aff",
    "usr/share/aws/dq/lib/dq-core-2.1.0.jar":
        "9e12ee09567e2a8c8a9381fe94691c0950448627ca9c30c133210c527e2e5923",
}

SDK_JAR = "bundle-2.55.8.jar"
SDK_URL = f"https://repo1.maven.org/maven2/software/amazon/awssdk/bundle/2.55.8/{SDK_JAR}"
SDK_SHA256 = "48be6d815ec9973cb20b3112b84fceeb5e3902a231f9175c33646c2936bc9557"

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
    return request.build_opener(DropAuthOnRedirect).open(req, timeout=180)


def save(source, dest, sha256):
    """Stream to a .part file and keep it only if the checksum matches."""
    part = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    with open(part, "wb") as out:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != sha256:
        part.unlink()
        raise SystemExit(f"Checksum mismatch for {dest.name}: {digest.hexdigest()}")
    part.rename(dest)
    print(f"  saved jars/{dest.name}")


def download_from_image(wanted):
    """Read the image layer by layer until every wanted file is found."""
    manifest = json.load(registry_get(f"manifests/{TAG}"))
    if "manifests" in manifest:
        digest = next(m["digest"] for m in manifest["manifests"] if m["platform"]["architecture"] == ARCH)
        manifest = json.load(registry_get(f"manifests/{digest}"))

    for number, layer in enumerate(manifest["layers"], 1):
        print(f"  searching layer {number}/{len(manifest['layers'])} ({layer['size'] / 1e6:.0f} MB)")
        with registry_get(f"blobs/{layer['digest']}") as blob, tarfile.open(fileobj=blob, mode="r|*") as tar:
            for member in tar:
                if member.isfile() and member.name in wanted:
                    sha256 = wanted.pop(member.name)
                    save(tar.extractfile(member), JARS / Path(member.name).name, sha256)
                    if not wanted:
                        return
    raise SystemExit(f"Not found in {REPO}:{TAG}: {', '.join(wanted)}")


def main():
    JARS.mkdir(exist_ok=True)

    missing = {path: sha for path, sha in IMAGE_JARS.items() if not (JARS / Path(path).name).exists()}
    if missing:
        print(f"Getting {len(missing)} JAR(s) from {REPO}:{TAG}")
        download_from_image(missing)

    sdk = JARS / SDK_JAR
    if not sdk.exists():
        print(f"Getting {SDK_JAR} from Maven Central (about 700 MB)")
        with request.urlopen(SDK_URL, timeout=120) as response:
            save(response, sdk, SDK_SHA256)

    print(f"JARs ready in {JARS}")


if __name__ == "__main__":
    main()
