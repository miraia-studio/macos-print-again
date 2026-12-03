// The test program for Logic.swift. Compiled with Logic.swift alone by
// tests/test_iphone_logic.py; exits 1 when a check fails. Synthetic names only.

import Foundation

var failures = 0

func check(_ ok: Bool, _ what: String, line: Int = #line) {
    if !ok {
        failures += 1
        print("FAIL line \(line): \(what)")
    }
}

let privateNames = ["Synthetic Mac Mini", "Synthetic-Mac-Mini", "synthuser"]

func queue(info: String, mm: String = "Synthetic Printer 100 (Resurrect)") -> Queue {
    return Queue(name: "Synthetic_Queue", info: info, makeAndModel: mm,
                 uuid: "urn:uuid:00000000-1111-2222-3333-444444444444", isShared: true)
}

@main
struct LogicTests {
    static func main() {
        // Requirement 1.1
        check(isResurrect(queue(info: "x")), "a Resurrect queue is listed")
        check(!isResurrect(queue(info: "x", mm: "Synthetic Printer 100")), "another queue is not")

        // Requirement 3.1: printer-info without " @ <host>"
        check(serviceName(queue(info: "Synthetic Printer (Resurrect 1.0)"), privateNames: privateNames)
              == "Synthetic Printer (Resurrect 1.0)", "printer-info as it is")
        check(serviceName(queue(info: "Synthetic Printer @ Synthetic Mac Mini"), privateNames: privateNames)
              == "Synthetic Printer", "the host suffix is cut")
        check(serviceName(queue(info: "Synthetic Printer @ elsewhere"), privateNames: privateNames)
              == "Synthetic Printer", "any suffix after ' @ ' is cut")

        // Requirement 3.2: private names, any letter case, and empty info
        check(serviceName(queue(info: "SYNTHUSER's printer"), privateNames: privateNames)
              == "Synthetic Printer 100 (Resurrect)", "the user name in another case")
        check(serviceName(queue(info: "printer of synthetic-mac-mini"), privateNames: privateNames)
              == "Synthetic Printer 100 (Resurrect)", "the LocalHostName")
        check(serviceName(queue(info: "  "), privateNames: privateNames)
              == "Synthetic Printer 100 (Resurrect)", "empty printer-info")
        check(serviceName(queue(info: " @ Synthetic Mac Mini"), privateNames: privateNames)
              == "Synthetic Printer 100 (Resurrect)", "only the suffix")

        // Requirement 3.3: at most 63 bytes, no split character
        let long = String(repeating: "é", count: 40)  // 80 bytes
        let cut = serviceName(queue(info: long), privateNames: privateNames)
        check(cut.utf8.count <= 63, "cut to 63 bytes")
        check(cut == String(repeating: "é", count: 31), "no split character")

        // Requirement 4.1 and 4.3: the record of the lessons file, filled
        let q = Queue(name: "Synthetic_Queue", info: "x",
                      makeAndModel: "Synthetic Printer 100 series (Resurrect)",
                      uuid: "urn:uuid:00000000-1111-2222-3333-444444444444", isShared: true)
        let expected = [
            "rp=printers/Synthetic_Queue",
            "ty=Synthetic Printer 100 series (Resurrect)",
            "adminurl=https://Synthetic-Mac-Mini.local.:631/printers/Synthetic_Queue",
            "note=",
            "pdl=application/pdf,image/jpeg,image/pwg-raster,image/urf",
            "Color=F",
            "Duplex=F",
            "UUID=00000000-1111-2222-3333-444444444444",
            "TLS=1.2",
            "URF=CP1,IS1-4-5-19,MT1-2-3-4-5-6,RS600,V1.4,W8",
            "txtvers=1",
            "qtotal=1",
        ]
        do {
            let pairs = try workingTXT(q, localHostName: "Synthetic-Mac-Mini")
            check(pairs.map { "\($0.0)=\($0.1)" } == expected, "the Working_TXT entries")
            var bytes: [UInt8] = []
            for e in expected { bytes.append(UInt8(e.utf8.count)); bytes += Array(e.utf8) }
            check(txtRecordBytes(pairs) == bytes, "the length-prefixed TXT bytes")
        } catch {
            check(false, "workingTXT threw \(error)")
        }

        // Requirement 4.2
        var bad = q
        bad.uuid = "00000000-1111-2222-3333-444444444444"
        check((try? workingTXT(bad, localHostName: "h")) == nil, "a uuid without urn:uuid: is refused")
        var tooLong = q
        tooLong.makeAndModel = String(repeating: "a", count: 260)
        do {
            _ = try workingTXT(tooLong, localHostName: "h")
            check(false, "a value over 255 bytes is refused")
        } catch let e as TXTError {
            check(e == .tooLong("ty"), "the long key is named")
        } catch {
            check(false, "unexpected error")
        }

        // Requirement 5.1
        check(jobStateWord(9) == "done" && jobStateWord(5) == "printing" && jobStateWord(3) == "waiting",
              "job state words")

        // Fixed texts, word for word
        check(Texts.warningOn == "While this is on, anyone on this network can print on this printer without a password.",
              "WARNING_ON")
        check(Texts.sharingOff == "Printer Sharing is off for this printer. Turn it on in System Settings → Printers & Scanners → click the printer → Share this printer on the network.",
              "SHARING_OFF")
        check(Texts.howTo == "To print from your iPhone, click Show to iPhone. Keep this window open while you print. Closing it stops the sharing.",
              "HOW_TO")
        check(Texts.showButton == "Show to iPhone" && Texts.stopButton == "Stop showing", "button labels")
        check(Texts.howTo.contains(Texts.showButton), "HOW_TO names the button")
        check(Texts.registerFailed(-65540) == "The printer could not be announced (error -65540).",
              "REGISTER_FAILED")

        if failures == 0 {
            print("OK")
            exit(0)
        }
        print("\(failures) failed")
        exit(1)
    }
}
