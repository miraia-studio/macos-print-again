// Read-only access to the local cupsd through libcups. Nothing here changes
// a queue: only cupsGetDests2, Get-Printer-Attributes and cupsGetJobs2.

import Foundation

struct JobLine: Identifiable, Equatable {
    var id: Int32
    var state: String
    var time: Date
}

private func option(_ name: String, _ dest: cups_dest_t) -> String {
    guard let value = cupsGetOption(name, dest.num_options, dest.options) else { return "" }
    return String(cString: value)
}

/// printer-uuid of one local queue, or "" when it cannot be read.
func readUUID(_ queue: String) -> String {
    var uri = [CChar](repeating: 0, count: 1024)
    let status = httpAssembleURI(HTTP_URI_CODING_ALL, &uri, Int32(uri.count), "ipp", nil,
                                 "localhost", ippPort(), "/printers/\(queue)")
    guard status == HTTP_URI_STATUS_OK, let request = ippNewRequest(IPP_OP_GET_PRINTER_ATTRIBUTES) else {
        return ""
    }
    ippAddString(request, IPP_TAG_OPERATION, IPP_TAG_URI, "printer-uri", nil, uri)
    ippAddString(request, IPP_TAG_OPERATION, IPP_TAG_KEYWORD, "requested-attributes", nil, "printer-uuid")
    guard let response = cupsDoRequest(nil, request, "/") else { return "" }
    defer { ippDelete(response) }
    guard let attribute = ippFindAttribute(response, "printer-uuid", IPP_TAG_URI),
          let value = ippGetString(attribute, 0, nil) else { return "" }
    return String(cString: value)
}

/// Every local queue (no instances), with the fields the window needs.
func readQueues() -> [Queue] {
    var dests: UnsafeMutablePointer<cups_dest_t>? = nil
    let count = cupsGetDests2(nil, &dests)
    defer { cupsFreeDests(count, dests) }
    guard let list = dests else { return [] }
    var queues: [Queue] = []
    for i in 0..<Int(count) {
        let dest = list[i]
        if dest.instance != nil { continue }
        let name = String(cString: dest.name)
        queues.append(Queue(name: name,
                            info: option("printer-info", dest),
                            makeAndModel: option("printer-make-and-model", dest),
                            uuid: "",
                            isShared: option("printer-is-shared", dest) == "true"))
    }
    return queues
}

/// The last `limit` jobs of a queue, newest first. No job names are read.
func readJobs(_ queue: String, limit: Int = 5) -> [JobLine] {
    var jobs: UnsafeMutablePointer<cups_job_t>? = nil
    let count = cupsGetJobs2(nil, &jobs, queue, 0, CUPS_WHICHJOBS_ALL)
    defer { cupsFreeJobs(count, jobs) }
    guard let list = jobs, count > 0 else { return [] }
    var lines: [JobLine] = []
    for i in 0..<Int(count) {
        let job = list[i]
        let when = job.completed_time > 0 ? job.completed_time : job.creation_time
        lines.append(JobLine(id: job.id, state: jobStateWord(Int32(job.state.rawValue)),
                             time: Date(timeIntervalSince1970: TimeInterval(when))))
    }
    lines.sort { $0.id > $1.id }
    return Array(lines.prefix(limit))
}
