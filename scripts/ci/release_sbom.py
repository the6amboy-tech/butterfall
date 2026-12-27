"""Write an SPDX 2.3 inventory for the release from the checked-out tag."""

import json
import re
import tomllib
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
REPO = "https://github.com/the6amboy-tech/butterfall"


def inventory():
    # Union of the client builds. A pinned package can occur in both locks.
    deps = set()
    for lock in ("scripts/brain-lock.txt", "scripts/brain-lock-windows.txt"):
        pins = re.findall(r"(?m)^([\w.-]+)==([^\s;]+)", (ROOT / lock).read_text())
        if not pins:
            raise ValueError(f"No pins in {lock}")
        for name, version in pins:
            deps.add(("pypi", re.sub(r"[-_.]+", "-", name.lower()), version))
    crates = tomllib.loads((ROOT / "clients/Cargo.lock").read_text())["package"]
    registry = {("cargo", p["name"], p["version"]) for p in crates if "checksum" in p}
    if not registry:
        raise ValueError("No pinned crates")
    return sorted(deps | registry)


def package(identifier, name, version, location, license_id="NOASSERTION"):
    return {
        "SPDXID": identifier,
        "name": name,
        "versionInfo": version,
        "downloadLocation": location,
        "filesAnalyzed": False,
        "licenseConcluded": license_id,
        "licenseDeclared": license_id,
        "copyrightText": "NOASSERTION",
    }


def document():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    main = "SPDXRef-Butterfall"
    packages = [package(main, "Butterfall", version, f"{REPO}/archive/refs/tags/v{version}.tar.gz", "MIT")]
    for index, (kind, name, pin) in enumerate(inventory()):
        dep = package(f"SPDXRef-Dep{index}", name, pin, "NOASSERTION")
        dep["externalRefs"] = [
            {
                "referenceCategory": "PACKAGE-MANAGER",
                "referenceType": "purl",
                "referenceLocator": f"pkg:{kind}/{name}@{quote(pin, safe='')}",
            }
        ]
        packages.append(dep)
    source = json.loads((ROOT / "src/butterfall/opensky.json").read_text())["version"]
    packages.append(
        package(
            "SPDXRef-OpenSky",
            "OpenSky",
            source,
            f"https://github.com/saadkamal/opensky/archive/refs/tags/v{source}.tar.gz",
            "MIT",
        )
    )
    return {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": f"Butterfall-{version}",
        "documentNamespace": f"{REPO}/spdx/{uuid.uuid4()}",
        "creationInfo": {
            "created": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "creators": ["Tool: Butterfall-release-inventory"],
        },
        "documentDescribes": [main],
        "packages": packages,
        "relationships": [
            {"spdxElementId": main, "relationshipType": "DEPENDS_ON", "relatedSpdxElement": p["SPDXID"]}
            for p in packages[1:]
        ],
    }


if __name__ == "__main__":
    print(json.dumps(document(), indent=2))
