"""Every fixed sentence and step text of the website.

The page code adds no other text. Placeholders in braces are filled with
str.format from the Data_File or a Reports_File; the page code escapes the
filled values.
"""

from __future__ import annotations

import datetime

HOME_INTRO = (
    "This site is for people with an older printer and a Mac, whose pages do not "
    "print or come out blank. For each printer model listed below, you get one "
    "installer package with an existing open-source driver, step-by-step "
    "instructions, and the source code of the exact version we built. The drivers "
    "are written by their open-source authors; we only package them.")
PRINTED = "Printed on paper with macOS {major} on {date}."
NOT_REPORTED = ("Nobody has reported a print with this model yet. "
                "It is on the list of the driver's authors.")
NOT_DONE = ("This installer does not make the printer visible to an iPhone. "
            "It does nothing for scanning.")
MACOS_SUPPORT = "This package supports macOS 13 and later. Only macOS 26 was tested."
REMOVAL_UNTRIED = ("Nobody has tried these removal steps yet. They will be checked "
                   "on a real Mac before we call them tested.")
REMOVAL_TRIED = "These removal steps were tried on macOS {major} on {date}."
DEVELOPMENT = "Development build. Do not publish."
VENDOR_NOTE = "{sentence} (Checked on {date}.)"
SOURCE_NOTE = "The file {path} lists the same paths."

# Not verified on macOS 26. Confirm in the real check.
OPEN_ANYWAY_STEPS = (
    "In Finder, open your Downloads folder and double-click {file}.",
    "macOS says that \"{file}\" was not opened. Click Done. "
    "Do not click Move to Trash.",
    "Open the Apple menu, choose System Settings, then click Privacy & Security "
    "in the sidebar.",
    "Scroll down to Security. Next to the line that says \"{file}\" was blocked, "
    "click Open Anyway. If you do not see Open Anyway, double-click {file} again, "
    "then come back here.",
    "In the window that opens, click Open Anyway, then enter your Mac login "
    "password or use Touch ID.",
    "The installer opens. Click Continue, then Install, and enter your password "
    "when asked.",
    "When the installer says the installation was successful, click Close.",
)

# Not verified on macOS 26. Confirm in the real check.
ADD_PRINTER_STEPS = (
    "Turn the printer on and connect it to the Mac by USB cable or to the same "
    "network.",
    "Open the Apple menu, choose System Settings, then click Printers & Scanners "
    "in the sidebar.",
    "Click Add Printer, Scanner or Fax.",
    "Click your printer in the list.",
    "Look at the Use field. It should say: {use_name}. If it does, click Add.",
)

# Not verified on macOS 26. Confirm in the real check.
CHOOSE_BY_HAND_STEPS = (
    "Click the Use menu and choose Select Software.",
    "Type part of {use_name} into the search field.",
    "Click {use_name} in the list, then click OK.",
    "Click Add.",
)

# Not verified on macOS 26. Confirm in the real check.
REMOVE_PRINTER = (
    "Open the Apple menu, choose System Settings, then click Printers & Scanners. "
    "Control-click the printer and choose Delete Printer, then confirm.")
OPEN_FOLDER = ("Open the folder {folder} in Finder: choose Go > Go to Folder, "
               "type {folder} and press Return.")
TRASH = "Choose File > Move to Trash, and confirm with an administrator password."
SELECT_PREFIX = (
    "Select the {count} files whose names start with Resurrect-{id}-. To do this, "
    "choose View > as List, click Name to sort by name, click the first of these "
    "files, then hold Shift and click the last one.")
SELECT_FOLDER = "Select the folder {id}."
SELECT_FILES = "Select {names}."

# Fixed English month names, so the date does not depend on the locale.
MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def format_date(date: datetime.date) -> str:
    """Write a date as day without leading zero, English month, four-digit year."""
    return f"{date.day} {MONTHS[date.month - 1]} {date.year:04d}"


def major(macos: str) -> str:
    """Return the part of a macOS version before the first dot."""
    return macos.split(".", 1)[0]

# Titles, headings and labels of the pages. Placeholders are filled and
# escaped like the sentences above.
HOME_TITLE = "Old printers on macOS with open-source drivers"
MODEL_TITLE = "{model_name} on macOS"
CREDIT_LINE = "Credit: {credit}."
LICENCE_LINE = "Licence: {licence}."
SOURCE_LINE = "Source: {source}"
MODELS_HEADING = "Printer models"
EXCLUDED_HEADING = "Models this package does not serve"
DOWNLOAD_HEADING = "Download"
PACKAGE_LABEL = "Installer package: {link}"
ARCHIVE_LABEL = "Source code archive: {link}"
SIZE_LINE = "Size: {size} bytes."
SHA256_LINE = "SHA-256: {sha256}"
INSTALL_HEADING = "Install the driver"
ADD_PRINTER_HEADING = "Add the printer"
USE_NAME_LINE = "The Use field should say: {use_name}"
BY_HAND_HEADING = "If the Use field says something else"
NOT_DONE_HEADING = "What this installer does not do"
SOURCE_HEADING = "Driver and source code"
DRIVER_LINE = "Driver: {name}."
COMMIT_LINE = "Built from the upstream commit {commit}."
REMOVAL_HEADING = "Remove the driver"
INSTALLED_HEADING = "Files the installer placed"
