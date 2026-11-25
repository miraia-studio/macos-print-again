# Requirements Document

## Introduction

The fake-printer feature has two parts. The Capture_Tool asks one printer for its identity and saves the replies, as the exact bytes received, in a Profile. The printer is either a real printer or the software reference printer `ippeveprinter`, which macOS ships and which is software, not hardware. The Fake_Printer is a TCP listener that replays those stored bytes in answer to PJL queries and records print jobs, so that later features can be tested and demonstrated without hardware.

The Fake_Printer never invents a reply. Every reply it sends comes from a Profile. It speaks only PJL. IPP replies are stored in the Profile so that later features can replay them through the system wrapper. The list of `@PJL INFO STATUS` replies reproduces one observation from one printer, and the cause of the stale reply in that observation is not known.

The Default_Profile can only be made by the person running the Capture_Tool against the real Brother DCP-1610W. Only the person runs a capture against a real printer. Until it exists, tests build their own Profiles.

## Glossary

- **Capture_Tool**: The command `python3 -m fakeprinter.capture`, which queries one printer and saves a Profile.
- **Fake_Printer**: The command `python3 -m fakeprinter`, a TCP listener that replays a Profile and records print jobs.
- **Profile**: A JSON file with a format version, an IPP section, a PJL section, and a metadata section (model name, capture date, which queries failed). The IPP section lists every IPP attempt with its IPP version and URI path, and the IPP version and URI path of the attempt that answered, or none.
- **Default_Profile**: The Profile captured from the Brother DCP-1610W, with identifying values removed, committed under `fakeprinter/profiles/`.
- **INFO_Query**: One of the PJL commands `@PJL INFO ID`, `@PJL INFO STATUS`, `@PJL INFO PAGECOUNT`.
- **Query_Connection**: A TCP connection whose data, until it closes, contains nothing but INFO_Query commands and PJL framing.
- **Print_Job**: The data received on a non-empty connection that is not a Query_Connection.
- **Identifying_Value**: A serial number, UUID, IPv4 or IPv6 address, MAC address, or hostname, including the address given to the Capture_Tool, and the home directory path and user name of the person running the Capture_Tool.

## Requirements

### Requirement 1: Capture replies from a printer

**User Story:** As a developer, I want to record what a real printer or the software reference printer `ippeveprinter` answers, so that tests replay real replies instead of invented ones.

#### Acceptance Criteria

1. WHEN the Capture_Tool is given a printer address, THE Capture_Tool SHALL first query the printer over IPP with `ipptool`, making the IPP attempts described in criteria 7 and 8.
2. WHEN the IPP query has finished, THE Capture_Tool SHALL explain that a printer which does not understand PJL may print the query text, and SHALL send INFO_Query commands to port 9100, or to the port given by `--pjl-port <number>`, only after the person confirms or when `--yes` is given.
3. THE Capture_Tool SHALL store each PJL reply as the exact bytes received, keyed by the INFO_Query that produced it, and SHALL send `@PJL INFO STATUS` twice and store both replies in order, even when they are identical.
4. THE Capture_Tool SHALL send only IPP attribute requests and INFO_Query commands, and SHALL never send print data.
5. IF no IPP attempt answers with a status-code that starts with `successful-ok`, the PJL query fails, or the person declines the PJL query, THEN THE Capture_Tool SHALL save a Profile containing the replies it did receive and SHALL record in the metadata which part did not answer and why.
6. IF no IPP attempt wrote any standard output and no PJL reply was received, THEN THE Capture_Tool SHALL save no Profile and SHALL exit with status 1.
7. WHEN the Capture_Tool queries the printer over IPP, THE Capture_Tool SHALL make its first attempts on the URI path `/ipp/print`, and SHALL make attempts on the URI path `/ipp` only when no attempt on `/ipp/print` answered with a status-code that starts with `successful-ok`.
8. WHEN the Capture_Tool makes IPP attempts on one URI path, THE Capture_Tool SHALL use only IPP versions 2.0 and 1.1, SHALL first try IPP version 2.0, and SHALL try IPP version 1.1 on the same path only when the version 2.0 attempt on that path did not answer with a status-code that starts with `successful-ok`.
9. THE Capture_Tool SHALL record in the Profile, for every IPP attempt, the IPP version and the URI path that the attempt used, as the path only (for example `/ipp`), without scheme, host or port.
10. WHEN an IPP attempt answers with a status-code that starts with `successful-ok`, THE Capture_Tool SHALL store the IPP output of that attempt and SHALL record the IPP version and URI path of that attempt as the IPP version and URI path that answered.
11. IF no IPP attempt answers with a status-code that starts with `successful-ok`, THEN THE Capture_Tool SHALL store the standard output of the first attempt that wrote any standard output, in the order `/ipp/print` 2.0, `/ipp/print` 1.1, `/ipp` 2.0, `/ipp` 1.1, and SHALL record none as the IPP version and URI path that answered.
12. THE Capture_Tool SHALL use port 631, or the port given by `--ipp-port <number>`, as the port in the URI of every IPP attempt, so that the software reference printer `ippeveprinter`, which cannot use port 631, can be queried.

### Requirement 2: Remove identifying values before saving

**User Story:** As a maintainer, I want captured Profiles to contain nothing that identifies a person's printer or network, so that Profiles can be committed to a public repository.

#### Acceptance Criteria

1. WHEN the Capture_Tool saves a Profile, THE Capture_Tool SHALL first replace with a placeholder every serial number, UUID and MAC address found by its form, every occurrence of the home directory path and user name of the person running the Capture_Tool, and every value of an IPP attribute known to hold an Identifying_Value.
2. THE Capture_Tool SHALL replace an IP address or hostname only where it appears in an IPP attribute known to hold addresses, inside a URI, or where it equals the address given to the Capture_Tool, and SHALL leave the `MFG`, `MDL` and `CMD` values of the IEEE 1284 device ID unchanged, except inside the value of an IPP attribute known to hold an Identifying_Value or addresses, which is replaced whole.
3. WHEN the Capture_Tool replaces Identifying_Values, THE Capture_Tool SHALL print each removed value and the reply it was found in.
4. WHEN the Capture_Tool has saved a Profile, THE Capture_Tool SHALL remind the person to read the Profile before committing it.

### Requirement 3: Profile files

**User Story:** As a test author, I want Profiles stored in one known place and format, so that tests and the Fake_Printer can load them.

#### Acceptance Criteria

1. THE Capture_Tool SHALL save Profiles under `fakeprinter/profiles/` in the repository, unless the `--output <path>` option gives another path.
2. IF the target Profile file already exists and `--overwrite` is not given, THEN THE Capture_Tool SHALL not write the file, SHALL say that `--overwrite` replaces it or `--output` chooses another path, and SHALL exit with status 1.
3. WHEN a saved Profile is loaded, THE stored PJL replies SHALL be byte-for-byte identical to the bytes in the saved file.
4. WHERE an original Profile has at most two `@PJL INFO STATUS` replies, THE freshly started Fake_Printer loaded with a Profile captured from a freshly started Fake_Printer running the original Profile SHALL answer the INFO_Query commands the Capture_Tool sends with the same replies as a freshly started Fake_Printer running the original Profile.
5. THE repository SHALL include the Default_Profile.
6. THE Capture_Tool SHALL save every Profile with format version 2, in which every IPP attempt has a URI path.
7. IF a Profile file has format version 1, THEN THE Fake_Printer SHALL refuse to load the Profile and SHALL tell the person to capture the Profile again with the Capture_Tool.

### Requirement 4: Answer PJL queries from the Profile

**User Story:** As a test author, I want the Fake_Printer to answer PJL queries exactly as the real printer did, so that probe and verify can be tested against real replies.

#### Acceptance Criteria

1. WHILE a connection has so far contained nothing but INFO_Query commands and PJL framing, THE Fake_Printer SHALL answer each INFO_Query that has a stored reply with exactly the stored bytes, in the order received.
2. WHEN a connection receives any data other than INFO_Query commands and PJL framing, THE Fake_Printer SHALL stop answering on that connection.
3. IF the Fake_Printer receives an INFO_Query with no stored reply, or any other PJL command, THEN THE Fake_Printer SHALL send nothing in reply.
4. WHERE the loaded Profile lists several replies for `@PJL INFO STATUS`, THE Fake_Printer SHALL return them in the listed order, advancing one position for every `@PJL INFO STATUS` query on any connection while it runs, and SHALL repeat the last one after the list is used up.
5. WHILE a connection is open, THE Fake_Printer SHALL accept and serve a new connection.

### Requirement 5: Record print jobs and count pages

**User Story:** As a test author, I want the Fake_Printer to keep every print job and raise its page counter, so that verify can be tested without paper.

#### Acceptance Criteria

1. WHEN a connection that is not a Query_Connection closes after sending data, THE Fake_Printer SHALL store its data as one Print_Job, byte for byte, and make Print_Jobs available to tests in the order their connections opened.
2. IF a connection is a Query_Connection or sends no data, THEN THE Fake_Printer SHALL not store a Print_Job.
3. WHEN a Print_Job has been stored, THE Fake_Printer SHALL raise the number in later `@PJL INFO PAGECOUNT` replies by 1, leaving all other bytes of the stored reply unchanged.
4. IF the Profile has a stored `@PJL INFO PAGECOUNT` reply that does not contain exactly one decimal number, THEN THE Fake_Printer SHALL refuse to load the Profile and SHALL say why; a Profile with no stored `@PJL INFO PAGECOUNT` reply is valid.

### Requirement 6: Command line

**User Story:** As a developer, I want two short commands with predictable output and exit codes, so that tests and the demo can start them and check the result.

#### Acceptance Criteria

1. THE Fake_Printer SHALL accept `--port <number>` with a default of 9100, and `--profile <path>` with the Default_Profile as default.
2. WHEN the Fake_Printer starts listening, THE Fake_Printer SHALL print the port it is actually listening on, including when `--port 0` lets the system choose a free port.
3. IF the Profile cannot be read or is not a valid Profile, THEN THE Fake_Printer SHALL print the file path and the problem and exit with status 1 before listening.
4. THE Capture_Tool SHALL accept `<address>`, `--pjl-port <number>`, `--ipp-port <number>`, `--yes`, `--output <path>` and `--overwrite`, and SHALL print the path of the saved Profile.
5. THE Fake_Printer and THE Capture_Tool SHALL exit with status 0 on success, 1 when the work fails (including a port already in use), and 2 for invalid arguments, and SHALL show a Python traceback only when `--debug` is given.
6. IF the value given to `--ipp-port` is not an integer from 1 to 65535, THEN THE Capture_Tool SHALL treat the value as an invalid argument and exit with status 2.
7. IF the value given to `--pjl-port` is not an integer from 1 to 65535, THEN THE Capture_Tool SHALL treat the value as an invalid argument and exit with status 2.
