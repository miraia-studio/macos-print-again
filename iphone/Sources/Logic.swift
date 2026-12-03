// The pure part of the iPhone sharing app (iphone-printing design, "Logic.swift").
// No libcups and no Bonjour call here, so the test program compiles with
// this file alone.

import Foundation

struct Queue: Equatable {
    var name: String          // the CUPS queue name
    var info: String          // printer-info
    var makeAndModel: String  // printer-make-and-model
    var uuid: String          // printer-uuid, "urn:uuid:..."
    var isShared: Bool        // printer-is-shared
}

enum Texts {
    static let noQueue = "No printer here uses a printagain driver yet. Install the driver for your printer first."
    static let sharingOff = "Printer Sharing is off for this printer. Turn it on in System Settings → Printers & Scanners → click the printer → Share this printer on the network."
    static let warningOn = "While this is on, anyone on this network can print on this printer without a password."
    static let txtFailed = "This printer's details cannot be announced."
    static let howTo = "To print from your iPhone, click Show to iPhone. Keep this window open while you print. Closing it stops the sharing."
    static let showButton = "Show to iPhone"
    static let stopButton = "Stop showing"
    static let showingNow = "Your iPhone can see this printer now."
    static let jobDoneNote = "\"Done\" means the printer took the job. Look at the paper to see that it printed."
    static func registerFailed(_ code: Int32) -> String {
        return "The printer could not be announced (error \(code))."
    }
}

let serviceType = "_ipps._tcp,_universal,_print"
let servicePort: UInt16 = 631
let maxServiceNameBytes = 63

func isResurrect(_ q: Queue) -> Bool {
    return q.makeAndModel.contains("(Resurrect)")
}

/// The name before a trailing " @ <anything>", as cupsd adds the host.
func withoutHostSuffix(_ s: String) -> String {
    if let range = s.range(of: " @ ", options: .backwards) {
        return String(s[s.startIndex..<range.lowerBound])
    }
    return s
}

/// Cut to at most `limit` bytes of UTF-8 without splitting a character.
func cutUTF8(_ s: String, limit: Int) -> String {
    var out = ""
    var used = 0
    for ch in s {
        let n = String(ch).utf8.count
        if used + n > limit { break }
        out.append(ch)
        used += n
    }
    return out
}

/// Requirement 3: printer-info without " @ host"; printer-make-and-model when
/// that is empty or holds one of the private names (any letter case).
func serviceName(_ q: Queue, privateNames: [String]) -> String {
    var name = withoutHostSuffix(q.info).trimmingCharacters(in: .whitespaces)
    let holdsPrivate = privateNames.contains { p in
        !p.isEmpty && name.range(of: p, options: .caseInsensitive) != nil
    }
    if name.isEmpty || holdsPrivate {
        name = q.makeAndModel
    }
    return cutUTF8(name, limit: maxServiceNameBytes)
}

enum TXTError: Error, Equatable {
    case badUUID
    case tooLong(String)
}

/// Requirement 4.1: the TXT record of 2 December 2026, filled from the queue.
func workingTXT(_ q: Queue, localHostName: String) throws -> [(String, String)] {
    let prefix = "urn:uuid:"
    guard q.uuid.hasPrefix(prefix), q.uuid.count > prefix.count else { throw TXTError.badUUID }
    let uuid = String(q.uuid.dropFirst(prefix.count))
    let pairs: [(String, String)] = [
        ("rp", "printers/\(q.name)"),
        ("ty", q.makeAndModel),
        ("adminurl", "https://\(localHostName).local.:631/printers/\(q.name)"),
        ("note", ""),
        ("pdl", "application/pdf,image/jpeg,image/pwg-raster,image/urf"),
        ("Color", "F"),
        ("Duplex", "F"),
        ("UUID", uuid),
        ("TLS", "1.2"),
        ("URF", "CP1,IS1-4-5-19,MT1-2-3-4-5-6,RS600,V1.4,W8"),
        ("txtvers", "1"),
        ("qtotal", "1"),
    ]
    for (k, v) in pairs where "\(k)=\(v)".utf8.count > 255 {
        throw TXTError.tooLong(k)
    }
    return pairs
}

/// Each entry "key=value" with its length in one byte before it.
func txtRecordBytes(_ pairs: [(String, String)]) -> [UInt8] {
    var bytes: [UInt8] = []
    for (k, v) in pairs {
        let entry = Array("\(k)=\(v)".utf8)
        bytes.append(UInt8(entry.count))
        bytes.append(contentsOf: entry)
    }
    return bytes
}

/// IPP job-state to the word the window shows.
func jobStateWord(_ state: Int32) -> String {
    switch state {
    case 3, 4: return "waiting"
    case 5: return "printing"
    case 6: return "stopped"
    case 7: return "cancelled"
    case 8: return "aborted"
    case 9: return "done"
    default: return "unknown"
    }
}
