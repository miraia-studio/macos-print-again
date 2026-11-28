> Superseded on 28 November 2026 by the new direction in `.kiro/steering/product.md`. Kept for history; do not build from it.

# Requirements Document

## Introduction

The volunteer-power feature is a Kiro Power for a Volunteer: a person who owns a printer that macOS cannot use and who works in Kiro. The Volunteer installs the Power and chooses a printer on the network. The Agent then does the work: it identifies the printer, decides which path applies, finds an open-source driver, builds and installs the driver, prints one Test_Page and checks the result. The Volunteer only chooses the printer, approves actions, and says what is on the paper. A run ends with a Solution_File and a redacted Profile, saved as files for a maintainer to review.

This feature replaces features 2 to 7 of the earlier build plan. It has no command-line tool of its own.

The Power lives in the `power/` folder of the repository. The repository root is not the Power, because the root holds the Brother DCP-1610W Profile and the lessons file.

The Power is built from the experience of getting one printer, the Brother DCP-1610W, to print. Its knowledge must still be general. The Power holds no answer for any one printer: no driver name, no resolution, no build flag that only one printer needs. Lessons appear only as general rules. The Brother DCP-1610W is used as a check, run from zero in an empty workspace, as if no solution existed.

The Power reuses the existing Capture_Tool, Redactor, Profile format 2, System_Wrapper and Fake_Printer from the fake-printer feature. Each reused module has one source in the repository.

The Driverless rule in Requirement 3 has been checked only against the software reference printer `ippeveprinter`. It has not been checked against a Real_Printer.

A Power cannot be assumed to enforce approval through permission rules. The approval rules in this document are therefore instructions the Power gives the Agent, and behaviour the Agent shows the Volunteer. The optional Custom_Agent adds permission rules as extra protection.

Two later features are not part of this one: a website for non-technical printer owners, and an owner app that applies reviewed Solution_Files without an AI.

## Glossary

- **Power**: The Kiro Power package this feature delivers, in the `power/` folder of the repository, following the Agent Plugins specification.
- **Agent**: Kiro, running with the Power active.
- **Volunteer**: The person who installs the Power and runs it against a printer they own.
- **Maintainer**: A person who reviews each Submission_Bundle before it is used.
- **MCP_Server**: The MCP server the Power ships. It is written by hand, uses only the Python standard library, and talks to Kiro over stdio.
- **Read_Only_Tool**: An MCP_Server tool that contacts only the printer and runs only local commands that change nothing on the machine.
- **Custom_Agent**: An optional Kiro custom agent file that the repository ships in `.kiro/agents/`, outside the Power.
- **Real_Printer**: A physical printer on the Volunteer's network. The software reference printer `ippeveprinter` and the Fake_Printer are not Real_Printers.
- **Capture_Tool**: The existing command `python3 -m fakeprinter.capture`, which queries one printer and saves a Profile.
- **Redactor**: The existing code in `fakeprinter/redact.py` that replaces Identifying_Values with placeholders.
- **System_Wrapper**: The existing module `resurrect/system.py`, the only module that runs external commands.
- **Profile**: A JSON file in the existing Profile format version 2, holding a printer's IPP and PJL replies.
- **Synthetic_Profile**: A Profile written by hand for the Unknown_Check. It says that it is synthetic in its file name and in its content, uses an invented model name, and lives under `tests/`.
- **Fake_Printer**: The existing command `python3 -m fakeprinter`, a TCP listener that replays a Profile and records print jobs.
- **Identifying_Value**: A value as defined in the fake-printer requirements: serial number, UUID, IP address, MAC address, hostname, and the home directory path and user name of the person running the tool.
- **Discovery_Output**: The output of `ippfind` or `lpinfo -v`. It can contain a UUID and a MAC address.
- **Driver_Source_List**: A fixed, short list in the Power of general places to look for an open-source printer driver, such as a printer database or a package list of printer drivers. Each entry names a source, not a driver for a given printer.
- **Path**: The result of routing. One of: Driverless (no driver needed), Standard_Language (a generic driver that macOS ships), Open_Source_Driver (an open-source driver supports the printer), Unknown (no driver is known, as defined in Requirement 3).
- **Fingerprint**: The identity data the Agent collected for a printer whose Path is Unknown: the Profile and the list of generic drivers macOS reports.
- **Page_Counter**: The number in the printer's reply to `@PJL INFO PAGECOUNT`.
- **Test_Page**: The single page the Agent sends to check an installed driver.
- **Recipe_Format**: The JSON format that describes how to make one printer family print: identity data used for matching, the driver source URL and the exact source commit, and the build, install and undo steps. Each step is a command with its data, not prose.
- **Solution_File**: A file in the Recipe_Format plus the check result of one run. It is exact enough for a program without an AI to apply it.
- **Submission_Bundle**: The redacted Solution_File and the redacted Profile from one run.
- **Brother_Check**, **Driverless_Check**, **Unknown_Check**: The checks in Requirement 8.

## Requirements

### Requirement 1: Power package and activation

**User Story:** As a Volunteer, I want to install the Power from a folder or a public repository URL, so that Kiro knows how to bring my printer back.

#### Acceptance Criteria

1. THE Power SHALL be the `power/` directory of the repository. THE Power SHALL conform to version 1.0.0 of the Agent Plugins specification and SHALL contain only the component types that specification defines.
2. THE Power SHALL contain a `plugin.json` manifest in which each of the fields `$schema`, `name`, `version`, `description`, `author` and `keywords` is present and not empty.
3. THE Power SHALL refer to every file it uses by a path relative to the Power directory, and each such path SHALL resolve to a file that exists inside the Power directory.
4. THE Power SHALL contain no absolute path, no user name and no Identifying_Value from the machine on which it was written.
5. THE Power manifest SHALL list keywords that a Volunteer uses when asking for help with a printer that does not print on macOS, and SHALL list no printer manufacturer, printer model or driver name.
6. THE Power SHALL include the MCP_Server, and every tool the MCP_Server offers SHALL be a Read_Only_Tool.
7. WHEN an MCP_Server tool runs, THE MCP_Server SHALL send network traffic only to the printer address given to the tool.
8. THE Agent SHALL run every action that changes the machine, including fetch, build, `sudo`, `lpadmin` and `lp`, as a shell command that it shows to the Volunteer and runs only after a yes, as Requirements 4, 5 and 6 describe. THE MCP_Server SHALL offer no tool for such an action.
9. THE repository SHALL keep one source for each reused module: the Capture_Tool, the Redactor, the Profile handling and the System_Wrapper. WHERE the Power contains a copy of a reused module, THE repository SHALL contain the copy check in Requirement 8, criterion 4.
10. THE Power SHALL contain neither the Brother DCP-1610W Profile nor the Fake_Printer.
11. THE Power SHALL contain the Driver_Source_List and the place where a Volunteer sends a Submission_Bundle.
12. WHEN the Power is active and the Volunteer asks Kiro for help with a printer that does not print on macOS, THE Agent SHALL run the steps in this order: identify, decide the Path, find the driver, fetch and build, install, verify, produce the Submission_Bundle. THE Agent SHALL skip a step only when another requirement in this document tells it to stop the run before that step.
13. WHEN the Agent starts a step, THE Agent SHALL tell the Volunteer in one plain sentence which step it is starting. WHEN the step ends, THE Agent SHALL tell the Volunteer in one plain sentence what the step found.
14. THE Power SHALL hold no printer-specific answer. It SHALL contain no driver name, printer model name, resolution value or build option that applies to one printer family only, and it SHALL pass the automated test in Requirement 8, criterion 1.
15. THE Power SHALL state each lesson from earlier fixes as a general rule. Each rule SHALL name one symptom that the Agent or the Volunteer can observe and at least one likely cause, without naming a printer model, a driver or a resolution value.
16. THE Power SHALL include, at minimum, general rules for these symptoms: the Page_Counter rose but the page is blank or wrong, with wrong printer language and unsupported resolution among the likely causes; and the Page_Counter did not rise.
17. WHERE the Volunteer uses the Custom_Agent, THE Custom_Agent SHALL set the permission `ask` for shell commands that use `sudo`, `lp` or `lpadmin`. The Power SHALL work without the Custom_Agent, and Requirement 5 applies with or without the Custom_Agent.

### Requirement 2: Choose and identify the printer

**User Story:** As a Volunteer, I want to pick my printer and have Kiro find out what it is, so that I do not need to know printer languages.

#### Acceptance Criteria

1. WHEN the Volunteer has not given a printer address, THE Agent SHALL list the printers it finds on the network with `ippfind`, using a browse timeout set with `-T`, show the name and address of each, and ask the Volunteer to choose one.
2. IF the Agent finds no printer on the network, THEN THE Agent SHALL tell the Volunteer that no printer was found and ask the Volunteer for the printer address.
3. WHEN the Agent saves Discovery_Output to a file, THE Agent SHALL first pass the Discovery_Output through the Redactor and SHALL save only the redacted copy. Showing Discovery_Output to the Volunteer in the conversation needs no redaction.
4. WHEN a printer is chosen, THE Agent SHALL identify the printer with the Capture_Tool, SHALL always pass `--output` with the Profile path, and SHALL save the result as a Profile. This feature does not change the Capture_Tool default output path.
5. WHEN the Capture_Tool asks for confirmation before it sends PJL queries, THE Agent SHALL show the Volunteer the Capture_Tool's warning that a printer which does not understand PJL may print the query text. THE Agent SHALL confirm the PJL queries, or give the Capture_Tool `--yes`, only after the Volunteer answers yes.
6. THE Agent SHALL decide the Path from the identity data the Profile contains, and SHALL not require an IEEE 1284 device ID, a `printer-device-id` attribute in the IPP reply, or a `CMD` field.
7. IF the Profile metadata records that the IPP query or the PJL query did not answer, or that the Volunteer declined the PJL query, THEN THE Agent SHALL tell the Volunteer which query has no data and the reason recorded in the Profile, and SHALL continue with the data that was received.
8. IF the Capture_Tool exits with status 1 and saves no Profile, THEN THE Agent SHALL tell the Volunteer that the printer answered neither the IPP query nor the PJL query. THE Agent SHALL ask the Volunteer to check the address and that the printer is on, and SHALL stop before deciding the Path.
9. THE Agent SHALL query only one printer per run, and SHALL send no query to a Real_Printer the Volunteer has not chosen.

### Requirement 3: Decide the Path

**User Story:** As a Volunteer, I want Kiro to tell me which kind of solution my printer needs, so that no driver is installed when none is needed.

#### Acceptance Criteria

1. IF the Profile contains IPP attributes in which `ipp-features-supported` includes `ipp-everywhere`, or `document-format-supported` includes `image/pwg-raster` or `image/urf`, THEN THE Agent SHALL report the Path Driverless, tell the Volunteer that macOS can use the printer without a driver, and stop before any fetch, build or install. This rule has been checked only against `ippeveprinter`.
2. IF the Path is not Driverless, the Profile names PCL or PostScript as a printer language, and the list of generic drivers that macOS reports contains a driver for that language, THEN THE Agent SHALL report the Path Standard_Language, name the generic driver from that list, and fetch and build no driver.
3. WHEN the Path is neither Driverless nor Standard_Language, THE Agent SHALL search each place in the Driver_Source_List for the printer model and for the printer language. The Agent may also search the web to find a driver's source URL and its statement of support.
4. IF a place in the Driver_Source_List names the printer model or its printer language together with an open-source driver, and that driver states support for the printer's model or language, THEN THE Agent SHALL report the Path Open_Source_Driver, name the driver and its source URL, and show the Volunteer the text where the driver states that support and the place that text was found.
5. IF no place in the Driver_Source_List names the printer model or its printer language, THEN THE Agent SHALL treat the driver as not known, report the Path Unknown, save a Fingerprint, print the Fingerprint path, tell the Volunteer in plain words what they can do next, and stop before any fetch, build or install.
6. WHEN the Agent reports a Path, THE Agent SHALL name each Profile attribute or reply that led to the Path, together with its value as it appears in the Profile.
7. THE Agent SHALL test the Paths in the order Driverless, Standard_Language, Open_Source_Driver, Unknown, and SHALL report only the first Path whose condition holds.
8. IF the Agent cannot get the list of generic drivers that macOS reports, THEN THE Agent SHALL tell the Volunteer that the list could not be read, SHALL not report the Path Standard_Language, and SHALL continue with the Open_Source_Driver test.

### Requirement 4: Fetch and build the driver

**User Story:** As a Volunteer, I want Kiro to fetch and build the open-source driver for me, so that I do not have to learn a build system.

#### Acceptance Criteria

1. WHEN the Agent is about to fetch driver source, THE Agent SHALL show the Volunteer the source URL, say in plain words that it will download code from that URL, build it, and install it as a system print filter, and fetch only after the Volunteer answers yes.
2. IF the Volunteer answers anything other than yes to the question in criterion 1, THEN THE Agent SHALL fetch nothing and SHALL stop the run before verification at the fetch step.
3. WHEN the Volunteer has answered yes under criterion 1, THE Agent SHALL fetch the driver source only from the source URL it showed. It SHALL fetch into a cache directory outside the Volunteer's workspace and outside the Power directory. It SHALL record the source URL and the full commit identifier it fetched.
4. WHEN the Agent repeats a run from an existing Solution_File, THE Agent SHALL fetch the exact commit recorded in that Solution_File and SHALL not fetch a newer commit.
5. IF the source URL cannot be reached, or the recorded commit does not exist at the source URL, THEN THE Agent SHALL stop before any build or install. It SHALL tell the Volunteer the URL, the commit and the error output.
6. THE Agent SHALL run every build step without `sudo`. IF a build step needs `sudo`, THEN THE Agent SHALL not run it as part of the build and SHALL handle it as an install step under Requirement 5.
7. IF a build step fails, THEN THE Agent SHALL show the Volunteer the failing command and its error output. For each later change to build commands or options, it SHALL record the command before the change, the command after the change, and the error that led to the change in the Solution_File.
8. IF the Agent has no further change to try, or the Volunteer asks it to stop, THEN THE Agent SHALL treat the driver as one that cannot be built. It SHALL stop before any install, show the Volunteer the last failing command and its error output, and save the Profile and the build log. It SHALL pass both through the Redactor and print the path of each saved file, so that the failure can be reported.
9. WHEN all build steps succeed, THE Agent SHALL tell the Volunteer that the build succeeded and name each built file that the install steps will use.
10. THE Agent SHALL copy no driver source code into the Submission_Bundle or the Volunteer's workspace. The Solution_File SHALL refer to the driver source only by source URL and commit identifier.

### Requirement 5: Install and undo with approval

**User Story:** As a Volunteer, I want to see and approve every command that changes my system, and to be able to remove what was installed, so that nothing stays on my Mac without my consent.

#### Acceptance Criteria

1. WHEN a step needs `sudo`, THE Agent SHALL show the exact command, say in one plain sentence what the command changes, and run the command only after the Volunteer answers yes.
2. WHEN a `sudo` step installs a CUPS filter or a PPD file, THE Agent SHALL name, before asking for approval, the destination path and the owner and file mode the file will have.
3. WHEN a step creates, changes or deletes a CUPS print queue, THE Agent SHALL show the exact command and the queue name, say whether a queue with that name already exists, and run the command only after the Volunteer answers yes.
4. THE Agent SHALL ask for approval of one command at a time. The command it runs SHALL be identical to the command it showed. A yes SHALL apply only to the command shown with it.
5. IF the Volunteer gives no answer, gives an unclear answer, or answers anything other than an explicit yes to an install command, THEN THE Agent SHALL not run the command, SHALL say which step was skipped, SHALL list the approved commands it has already run in this run, and SHALL stop the run before verification. After the stop, THE Agent SHALL run no further command that changes the system other than undo commands approved under criterion 11.
6. IF an approved install command fails, THEN THE Agent SHALL show the failed command and its full error output, SHALL run no later install step, and SHALL propose a corrected command shown in full.
7. WHEN the Agent proposes a corrected command after a failure, THE Agent SHALL run the corrected command only after a new yes for that command, and SHALL apply criterion 5 if no such yes is given.
8. WHEN installation completes, THE Agent SHALL name the print queue it created or changed, give the full path of each driver file it installed, and list each approved command it ran.
9. THE Power SHALL give the Agent the approval rules in this requirement as instructions, and SHALL not depend on Kiro permission settings or the Custom_Agent to enforce them.
10. WHEN a run stops after the Agent installed a file or created a print queue, or WHEN the Volunteer asks to undo, THE Agent SHALL list every file it installed and every print queue it created in the run, and SHALL show the exact command that removes each one.
11. WHEN the Agent offers an undo command, THE Agent SHALL run the command only after the Volunteer answers yes to that command, under criterion 4.
12. IF the Volunteer answers anything other than yes to an undo command, THEN THE Agent SHALL not run the command and SHALL name the file or print queue that remains on the system.
13. THE Agent SHALL record each undo command in the Solution_File, next to the install step it reverses.

### Requirement 6: Verify on paper

**User Story:** As a Volunteer, I want Kiro to check that the printer really printed, so that a blank page is never reported as success.

#### Acceptance Criteria

1. WHEN the Agent is about to send the Test_Page to a Real_Printer, THE Agent SHALL tell the Volunteer that exactly one page will be printed and what content the Test_Page should show, and SHALL send the Test_Page only after the Volunteer answers yes.
2. WHEN the Agent verifies an installed driver, THE Agent SHALL read the Page_Counter once before the Test_Page is sent and once after the Volunteer reports that the printer has stopped, and SHALL show both values.
3. WHEN the Test_Page has been sent, THE Agent SHALL ask the Volunteer what is on the paper and SHALL report no result until the Volunteer answers.
4. WHEN the Agent reports the result, THE Agent SHALL report success only if the Page_Counter value read after the Test_Page is greater than the value read before it, and the Volunteer confirms that the content named in criterion 1 is on the paper.
5. IF the Page_Counter rose and the Volunteer reports a blank page or content other than the content named in criterion 1, THEN THE Agent SHALL report partial success and SHALL name the most likely causes from the general rules, including wrong printer language and unsupported resolution.
6. IF the Page_Counter value read after the Test_Page is equal to or less than the value read before it, THEN THE Agent SHALL report failure and SHALL name the most likely causes from the general rules.
7. IF the printer gives no reply to `@PJL INFO PAGECOUNT`, or gives a reply that holds no page count number, when the Agent reads it under criterion 2, THEN THE Agent SHALL tell the Volunteer that the Page_Counter cannot be read.
8. IF the Page_Counter cannot be read and the Volunteer confirms that the content named in criterion 1 is on the paper, THEN THE Agent SHALL report the result paper confirmed, page counter not available, and SHALL not report success.
9. IF the Page_Counter cannot be read and the Volunteer reports a blank page or content other than the content named in criterion 1, THEN THE Agent SHALL report the result unconfirmed and SHALL name the most likely causes from the general rules.
10. WHEN the Agent changes the driver configuration after a partial success or failure, THE Agent SHALL tell the Volunteer what it changed and SHALL get a new yes, as in criterion 1, before sending another Test_Page.
11. IF the Volunteer answers anything other than yes to the question in criterion 1 or criterion 10, THEN THE Agent SHALL not send the Test_Page, SHALL say that verification was skipped, and SHALL report the result as unconfirmed.
12. IF a reply to `@PJL INFO STATUS` reports an error or a not-ready state, THEN THE Agent SHALL send `@PJL INFO STATUS` at least once more, and SHALL report the state to the Volunteer or act on it only if the later reply reports the same state.

### Requirement 7: Produce and show the Submission_Bundle

**User Story:** As a Volunteer, I want a solution file and a cleaned profile I can send in, so that the next owner of this printer gets a reviewed answer.

#### Acceptance Criteria

1. WHEN a run ends, THE Agent SHALL write a Solution_File in the Recipe_Format that records the Path, the identity values used for matching, the driver source URL and commit, the build, install and undo steps that worked, the Page_Counter values before and after the Test_Page, and the Volunteer's description of the paper, and SHALL record each of these values that the run did not reach as not reached.
2. THE Agent SHALL write each build, install and undo step in the Solution_File as a command with its data, exact enough for a program without an AI to run the step, and SHALL write no step as prose only.
3. WHEN a run ends, THE Agent SHALL record in the Solution_File exactly one result, which is one of success, partial success, failure, unconfirmed, paper confirmed page counter not available, not confirmed on paper, or stopped before verification, and SHALL record the step at which the run stopped when the result is stopped before verification.
4. WHEN the Agent writes the Submission_Bundle, THE Agent SHALL pass the Profile and the Solution_File through the Redactor, using the printer address, the Volunteer's user name and the Volunteer's home directory path, and SHALL put only the redacted copies in the Submission_Bundle.
5. WHEN the Redactor has processed the Profile and the Solution_File, THE Agent SHALL list each removed value together with the file and the place in that file where the value was found.
6. WHEN the Redactor processes a Solution_File, THE Redactor SHALL leave the driver source URL, the commit, the build steps, the install steps and the undo steps unchanged in the redacted copy.
7. WHEN a new run reads a redacted Solution_File, THE Agent SHALL repeat the recorded build and install steps without any other file from the earlier run, SHALL take the printer address, user name and home directory path from the new run, and SHALL ask for approval as Requirements 4 and 5 require.
8. FOR ALL Solution_Files written by the Agent, reading a Solution_File and writing the result again SHALL produce a Solution_File that records the same Path, identity values, driver source URL, commit, build steps, install steps, undo steps, Page_Counter values, description of the paper and result (round-trip property).
9. WHEN the Submission_Bundle is ready, THE Agent SHALL show the Volunteer the full content of every file in the Submission_Bundle and the list of removed values.
10. THE Agent SHALL upload, send or share no part of the Submission_Bundle. The Submission_Bundle consists of files only.
11. WHEN the Submission_Bundle is ready, THE Agent SHALL print the path of each file in the Submission_Bundle, name the place given in the Power where the Volunteer can send the files, and tell the Volunteer that a Maintainer reviews every submission before it is used.

### Requirement 8: Checks without new hardware

**User Story:** As a maintainer, I want to check the Power with the hardware I already have, so that the Power is known to work before volunteers use it.

#### Acceptance Criteria

1. THE repository SHALL contain an automated test that fails when any file in the Power contains, in any letter case, a string from a ban list of strings that belong to the Brother DCP-1610W solution. The ban list is maintained in the test and includes at least `brlaser`, `DCP-1610`, `DCP-1600`, `CMAKE_POLICY_VERSION_MINIMUM`, `600dpi`, `600 dpi`, `XL2HB`, `brother-hbp` and `pdewacht`. The test catches only the listed strings and does not prove that the Power holds no other printer-specific answer.
2. IF the ban-list test finds a listed string, THEN THE automated test SHALL fail and name each file and each listed string it found.
3. THE automated tests for the Power SHALL run with `.venv/bin/python -m unittest` and need no Real_Printer, no network access and no `sudo`. THE automated tests for the MCP_Server SHALL start the MCP_Server and send requests to it over stdio.
4. WHERE the Power contains a copy of a reused module, THE repository SHALL contain an automated test that fails when the copy differs from its source, and that names each copy that differs.
5. THE repository SHALL contain an automated test that applies the Driverless rule in Requirement 3, criterion 1, to the stored Profile `fakeprinter/profiles/ippeveprinter.json`, and that passes only when the result is the Path Driverless (Driverless_Check, automated part).
6. WHEN the Power is run against a live `ippeveprinter`, THE Agent SHALL report the Path Driverless, name the identity values that led to the Path, and stop before any fetch, build or install (Driverless_Check, manual part).
7. WHEN the Power is run against a Synthetic_Profile, THE Agent SHALL report the Path Unknown, save a Fingerprint, print the Fingerprint path, and stop before any fetch, build or install (Unknown_Check).
8. THE Synthetic_Profile SHALL contain the word synthetic in its file name and in its content, SHALL use an invented model name, and SHALL be stored under `tests/` and not under `fakeprinter/profiles/`.
9. WHEN the Power is run from zero against the Volunteer's real Brother DCP-1610W, THE Agent SHALL reach the Path Open_Source_Driver (Brother_Check). "From zero" means an empty workspace that holds no Solution_File and no Profile from an earlier run for this printer.
10. THE Brother_Check SHALL pass only when the Page_Counter after the Test_Page is higher than the Page_Counter before it and the Volunteer has confirmed that the expected content is on the paper. In every other case the Brother_Check SHALL be reported as not passed.
11. IF the Agent runs against the Fake_Printer, THEN THE Agent SHALL treat a stored print job and a raised Page_Counter as the counter evidence, SHALL report the result as not confirmed on paper, and SHALL not report success.
