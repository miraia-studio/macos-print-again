// One Bonjour registration at a time, with DNSServiceRegister. The
// registration lives as long as its DNSServiceRef; DNSServiceRefDeallocate
// ends it, and so does the end of the process.

import Foundation

final class Announcer {
    private var ref: DNSServiceRef? = nil
    /// Called on the main queue when mDNSResponder reports an error later.
    var onError: ((Int32) -> Void)? = nil

    var isOn: Bool { return ref != nil }

    /// Returns 0 when the registration was made, otherwise the error number.
    func start(name: String, txt: [UInt8]) -> Int32 {
        stop()
        var newRef: DNSServiceRef? = nil
        let context = Unmanaged.passUnretained(self).toOpaque()
        let error: DNSServiceErrorType = txt.withUnsafeBufferPointer { buffer in
            DNSServiceRegister(&newRef, 0, 0, name, serviceType, nil, nil,
                               servicePort.bigEndian, UInt16(buffer.count),
                               buffer.baseAddress, announcerReply, context)
        }
        if error != DNSServiceErrorType(kDNSServiceErr_NoError) {
            return error
        }
        DNSServiceSetDispatchQueue(newRef, DispatchQueue.main)
        ref = newRef
        return 0
    }

    func stop() {
        if let current = ref {
            DNSServiceRefDeallocate(current)
            ref = nil
        }
    }

    fileprivate func reply(_ error: DNSServiceErrorType) {
        if error != DNSServiceErrorType(kDNSServiceErr_NoError) {
            stop()
            onError?(error)
        }
    }

    deinit { stop() }
}

private let announcerReply: DNSServiceRegisterReply = { _, _, error, _, _, _, context in
    guard let context = context else { return }
    Unmanaged<Announcer>.fromOpaque(context).takeUnretainedValue().reply(error)
}
