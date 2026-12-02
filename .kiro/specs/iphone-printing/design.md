# Design Document

## Overview

```mermaid
flowchart LR
  P[iPhone] -- ipps 631 --> Q[cupsd, shared Resurrect_Queue] --> R[cgpdftoraster] --> S[rastertobrlaser-resurrect] --> T[printer]
  U[Sharing_App, switch on] -- DNSServiceRegister --> V[_ipps._tcp,_universal,_print + Working_TXT]
  V -.-> P
```

The app only reads from cupsd and registers one Bonjour service. Everything a print needs is already in cupsd and the driver package.

## Files

```
iphone/
  Sources/Logic.swift        pure: service name, TXT, queue filter, job state words, texts
  Sources/Cups.swift         libcups: list queues, read attributes, read jobs
  Sources/Bonjour.swift      DNSServiceRegister / DNSServiceRefDeallocate
  Sources/App.swift          SwiftUI window, @main
  Sources/Bridge.h           #include <cups/cups.h> and <dns_sd.h>
  Tests/LogicTests.swift     a main() that checks Logic.swift and exits 1 on a failure
  reports.json               prints from an iPhone, only from the maintainer's words
resurrect/iphone/
  __init__.py, __main__.py   python3 -m resurrect.iphone build|package
  compile.py                 swiftc per architecture, lipo, bundle, checks
  package.py                 component plist, pkgbuild, productbuild, checks, data.json
```

`Logic.swift` imports only `Foundation`. It has no libcups or Bonjour call, so `LogicTests.swift` compiles with it alone.

## Logic.swift

- `struct Queue { name, info, makeAndModel, uuid, isShared }`.
- `isResurrect(_ q: Queue) -> Bool`: `makeAndModel` contains "(Resurrect)".
- `serviceName(_ q: Queue, privateNames: [String]) -> String`: Requirement 3. `privateNames` holds the computer name, the LocalHostName and the user name. App.swift reads them at run time with `SCDynamicStoreCopyComputerName`, `SCDynamicStoreCopyLocalHostName` (SystemConfiguration, under `/System/`) and `NSUserName()`.
- `workingTXT(_ q: Queue, localHostName: String) throws -> [(String, String)]`: Requirement 4.1 and 4.2.
- `txtRecordBytes(_ pairs) -> [UInt8]`: each entry `key=value` prefixed by its length in one byte, as `TXTRecordCreate` would write it.
- `jobStateWord(_ ippJobState: Int32) -> String`: 3 waiting, 4 held as waiting, 5 printing, 6 stopped, 7 cancelled, 8 aborted, 9 done.
- The fixed texts of the requirements, word for word.

## Cups.swift

`cupsGetDests2(CUPS_HTTP_DEFAULT, &dests)`; for each dest `cupsGetOption` for `printer-info`, `printer-make-and-model`, `printer-is-shared`. `printer-uuid`: an IPP `Get-Printer-Attributes` request to `/printers/<name>` on the local cupsd with `cupsDoRequest`, then `ippFindAttribute(response, "printer-uuid", IPP_TAG_URI)`. Jobs: `cupsGetJobs2(CUPS_HTTP_DEFAULT, &jobs, name, 0, CUPS_WHICHJOBS_ALL)`, sorted by id, last five; only `id`, `state` and `completed_time`/`creation_time` are used. Deprecated libcups calls are allowed; their warnings are not errors.

## Bonjour.swift

`DNSServiceRegister(&ref, 0, 0, name, "_ipps._tcp,_universal,_print", nil, nil, htons(631), len, txt, callback, ctx)`, then `DNSServiceSetDispatchQueue(ref, .main)`. Off and quit: `DNSServiceRefDeallocate(ref)`. `applicationWillTerminate` turns it off. The callback with an error sets the switch off and shows REGISTER_FAILED.

## Build

Per architecture `a` in `arm64`, `x86_64`:

```
swiftc -O -target <a>-apple-macos13.0 -import-objc-header iphone/Sources/Bridge.h \
  -lcups -framework SystemConfiguration -parse-as-library \
  iphone/Sources/*.swift -o <work>/app-<a>
```

then `lipo -create`, the bundle `printagain iPhone Sharing.app/Contents/{MacOS,Info.plist}`, and the checks of the builder's `compile.check_filter` reused on the executable (both architectures, libraries only under `/usr/lib/` and `/System/`, `minos` 13.0). The bundle id is `<prefix>.iphone-sharing`, with the builder's `--identifier-prefix` rule and default.

Signing: `codesign --force --sign <application identity> --options runtime --timestamp <app>` with the builder's `sign.sign_program` (package-signing). No entitlements: the app needs no network server of its own and no sandbox exception.

Package: `pkgbuild --analyze --root <stage>` writes the component plist; `package.py` sets `BundleIsRelocatable` to false and `BundleOverwriteAction` to `upgrade`, then `pkgbuild --root <stage> --component-plist <plist> --install-location /Applications --identifier <prefix>.iphone-sharing.app --version <v> --ownership recommended --info <pkginfo>`. `productbuild --synthesize`, the builder's `edit_distribution` with the minimum and `<title>printagain iPhone Sharing <v></title>`, `productbuild`, the builder's repack and checks, then `sign.sign_package`.

## Tests

- `tests/test_iphone_logic.py`: compiles `Logic.swift` and `LogicTests.swift` with `swiftc` into a temporary folder and runs it; skipped with "swiftc not found" without it. `LogicTests.swift` covers Requirement 3.4 and 4.3 and the queue filter, with synthetic names only.
- `tests/test_iphone_build.py`: the `swiftc` arguments and that every source is compiled; `Info.plist` keys; the component plist edit; the relocate check (an empty `<relocate/>` passes, a `<bundle>` inside it stops); `data.json` fields; and the source rules: the Swift sources contain, as whole names, no `Process(`, `NSTask`, `posix_spawn`, `system(`, `lpadmin`, `cupsctl`, `cupsAdd`, `cupsSetServer`, `AuthorizationCreate`, `sudo`, no IPv4 address and no `/Users/`.
