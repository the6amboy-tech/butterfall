# Provenance

Butterfall is an MIT-licensed derivative of Walid Boulanouar and contributors' voice-and-screen agent, based on source revision `67d375713405aab12cea4bc5eadab121d822af71`.

The original copyright and permission notice is preserved verbatim in LICENSE. Butterfall adds its own product identity, Python namespace, CLI and environment variables, native module names, app identifiers, independent Windows installer GUIDs, release endpoints, icons and source-build documentation.

The streaming architecture, provider integrations, action safety checks, native backends and regression suite are retained. Historical model scores, model picks and benchmark recordings are inherited evidence about that earlier code, not newly measured Butterfall performance. See VALIDATION.md for checks performed on this distribution.

## OpenSky

[OpenSky 0.9.18](https://github.com/saadkamal/opensky/tree/84b73fba3e4b82ebfff777848c0716fd1aa8a20d) by Saad Kamal and Opensky contributors is pinned at that revision in the `vendor/opensky` submodule. Its MIT notice is retained in the submodule and copied to [OPENSKY-LICENSE.txt](src/butterfall/OPENSKY-LICENSE.txt). The import script extracts command, shortcut, alias and stop tables for the Mac adapter. See [Mac commands and workflows](docs/opensky.md) for runtime scope and regeneration.
