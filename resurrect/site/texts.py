"""Every fixed sentence and step text of the website.

The page code adds no other text. Placeholders in braces are filled with
str.format from the Data_File or a Reports_File; the page code escapes the
filled values.
"""

from __future__ import annotations

import datetime
import math

# Fixed_Texts of requirements.md "Fixed texts", word for word.
SITE_NAME = "printagain"
HOME_HEADING = "Does your printer print blank pages from your Mac?"
HOME_FREE = ("Completely free. No account, no ads, nothing to pay, now or later. "
             "A non-profit project; all the code is public.")
HOME_PROBLEM = (
    "macOS can pick a general driver that the printer does not understand. The "
    "pages can then come out blank, or nothing prints, and macOS shows no error. "
    "Find your printer below. For each model you get one free installer with an "
    "open-source driver, and short steps. The drivers are written by their "
    "open-source authors; we only package them.")
SEARCH_LABEL = "Find your printer model"
SEARCH_PLACEHOLDER = "For example DCP-1610W"
SEARCH_HINT = "Open your printer's brand below to see its models."
SEARCH_NONE = "No model matches. Try only the number, for example 1610."
BRAND_SUMMARY = "{manufacturer} ({count})"
EXCLUDED_SUMMARY = ("Models the driver lists but this installer does not serve "
                    "({count})")
SOURCES_HEADING = "Where the drivers come from"
MODEL_HEADING = "{model_name} on a Mac"
FOR_YOU_HEADING = "Is this for you?"
FOR_YOU = ("Yes, if you have a {model_name} and a Mac with macOS 13 or later, and "
           "your pages come out blank or nothing prints.")
DOWNLOAD_BUTTON = "Download the installer"
DOWNLOAD_LINE = ("{file}, {size}. Free. Not signed yet, so step 1 takes a few "
                 "more clicks.")
WHY_BLOCKED = (
    "macOS opens an installer without asking only when it is signed with a "
    "certificate from Apple and checked by Apple. Ours is not signed yet. These "
    "steps tell macOS that you want to open it anyway.")
NOT_DONE_HEADING = "What this does not do"
NOT_DONE = ("This installer adds printing only. It does not make the printer "
            "visible to an iPhone, and it does not set up scanning on a model "
            "that can scan.")
REMOVAL_HEADING = "Remove the driver again"
REMOVAL_SUMMARY = "Show the {count} removal steps"
TECH_SUMMARY = "Technical details: driver, licence, checksums and installed files"
FILES_HEADING = "Files the installer places ({count})"
BY_HAND_SUMMARY = "If the Use field says something else"
TESTED_LABEL = "How far this model is tested:"
SOURCE_LINK = "Source code of this exact version"
MAKER_FIX_LABEL = "Maker and model name changed by us:"
HOME_BUILD_HEADING = "Build the installer yourself"
HOME_BUILD_TEXT = ("You can build the installer yourself on your own Mac: by hand, "
                   "or with a Kiro power that we are preparing.")
HOME_BUILD_LINK = "How to build it yourself"
MODEL_BUILD_LINK = "Build this installer yourself on your own Mac"
FAMILIAR_HEADING = "Does this look familiar?"
FAMILIAR_NOTE = (
    "These are reports from people with printers like yours. We do not know "
    "whether our installer fixes each of them. Our driver is built for Apple silicon and Intel Macs, "
    "so it does not need Rosetta. We tested it only on macOS 26.")
BUILD_HEADING = "Build the installer yourself"
BUILD_INTRO = ("You can build the same installer on your own Mac. Everything on "
               "this site is made from public code.")
BUILD_FOR_HEADING = "This is for you if"
BUILD_CASE_OWN = ("your printer is here, but you want a package built on your "
                  "own Mac;")
BUILD_CASE_NEW = ("your printer is not here, but an open-source driver supports "
                  "it.")
BUILD_HOW_HEADING = "How"
BUILD_STEP_REPO = "Open the repository: {link}"
BUILD_STEP_README = ("Follow the README. The build shows every command before it "
                     "runs and never asks for your password.")
BUILD_NO_REPO = ("The link to the source repository is added when the site is "
                 "published.")
BUILD_POWER = (
    "For Kiro, we are preparing a ready power that helps you write a recipe for "
    "another open-source driver. It is not published yet.")

# The familiar reports of the design, "The familiar reports": (text, source,
# date, url). The human checked them on 29 November 2026. An item with url
# None is shown as plain text, with no link.
FAMILIAR_ITEMS = (
    ("People with Brother laser printers report that printing stops with "
     "\"Filter failed\".",
     "MacRumors forum", "30 June 2026",
     "https://forums.macrumors.com/threads/print-to-old-brother-not-working."
     "2484775/"),
    ("An owner asks: \"Do I have to throw away my relatively new Brother "
     "HL-1210W?\"",
     "MacPowerUsers forum", "October 2026",
     "https://talk.macpowerusers.com/t/do-i-have-to-throw-away-my-relatively-"
     "new-brother-hl-1210w-unfortunately-it-doesnt-support-macos-27/47265"),
    ("Apple says macOS 27 is the final release to support Rosetta, which runs "
     "apps made for Intel Macs.",
     "Apple Developer news", "1 September 2026",
     "https://developer.apple.com/news/?id=w5ngl9k2"),
    ("A new Mac, the printer added for the first time, blank pages and no "
     "error.",
     "the maintainer, Brother DCP-1610W", "October 2026", None),
)

# Sentences of the design's "Fixed texts".
PRINTED = "Printed on paper with macOS {major} on {date}."
NOT_REPORTED = ("Nobody has reported a print with this model yet. "
                "It is on the list of the driver's authors.")
MACOS_SUPPORT = "This package supports macOS 13 and later. Only macOS 26 was tested."
REMOVAL_UNTRIED = ("Nobody has tried these removal steps yet. They will be checked "
                   "on a real Mac before we call them tested.")
REMOVAL_TRIED = "These removal steps were tried on macOS {major} on {date}."
DEVELOPMENT = "Development build. Do not publish."
VENDOR_NOTE = "{sentence} (Checked on {date}.)"
SOURCE_NOTE = "The file {path} lists the same paths."

# Top row, page titles and the labels of the sources block, the familiar
# items, the source link and the technical Fold. The requirements do not
# fix this wording. There is no footer credit (design, "Credits").
# Every <title> is PAGE_TITLE with {title} one of the three titles and
# {site} the SITE_NAME (Requirement 2.15).
SITE_LINE = "Open-source printer drivers for the Mac"
PAGE_TITLE = "{title} - {site}"
HOME_TITLE = "Open-source printer drivers for the Mac"
MODEL_TITLE = "{model_name} on macOS"
BUILD_TITLE = "Build the installer yourself"
FAMILIAR_SOURCE = "{source}, {date}"
SOURCE_LINK_TEXT = "{link}, {size}"
DRIVER_LINE = "Driver: {name}."
CREDIT_LINE = "Credit: {credit}."
LICENCE_LINE = "Licence: {licence}."
SOURCE_LINE = "Source: {source}"
COMMIT_LINE = "Built from the upstream commit {commit}."
TECH_PACKAGE = "Installer package: {file}"
TECH_ARCHIVE = "Source code archive: {file}"
TECH_SIZE = "Size: {size}."
SHA256_LINE = "SHA-256: {sha256}"

# Seen on macOS 26.5.2 in the real check, 29 and 30 November 2026, on a
# Mac set to British English (Bin for Trash).
BIN_NOTE = "On a Mac set to British English, Trash is called Bin."
INSTALL_STEPS = (
    ("Open the installer.", (
        "In your Downloads folder, double-click {file}. macOS says \"{file}\" "
        "Not Opened. Click Done, not Move to Trash.",
        "Open the Apple menu, choose System Settings, click Privacy & Security, "
        "and scroll down to Security.",
        "Next to \"{file}\" was blocked to protect your Mac, click Open Anyway. "
        "macOS asks: Open \"{file}\"? Click Open Anyway. Do not click Move to "
        "Trash, even though it is the blue button. Then use Touch ID, or click "
        "Use Password\u2026 and enter your Mac password.",
        "In the installer, click Continue, then Install. Use Touch ID or your "
        "password again. When it says the installation was successful, click "
        "Close. If macOS asks whether to move the installer to the Trash, click "
        "Keep or Move to Trash; either is fine.",
    )),
    ("Add the printer.", (
        "Turn the printer on. Connect it by USB cable, or to the same network as "
        "the Mac.",
        "Open the Apple menu, choose System Settings, click Printers & Scanners, "
        "then Add Printer, Scanner or Fax\u2026. Stay on the Default tab of the "
        "Add Printer window. If your printer is not in the list after a minute, "
        "turn the printer off and on, and wait about a minute.",
        "Click your printer. In the Use field, choose the driver {use_name}. "
        "macOS may fill it in by itself. Click Add.",
    )),
    ("Print a page from any app with File > Print, and choose the printer you "
     "just added. If nothing prints, turn the printer off and on; the waiting "
     "page prints by itself about a minute later.", ()),
)

# The alt texts of the screenshots that pages.SCREENSHOTS places after
# install sub-steps. The screenshots were taken on a Mac set to British
# English. None shows a model name, so every Model_Page can show them.
ALT_NOT_OPENED = ("The window that says the installer was not opened, with the "
                  "buttons Done and Move to Bin.")
ALT_OPEN_ANYWAY_LINE = ("Privacy & Security settings with the line that says the "
                        "installer was blocked, and the button Open Anyway.")
ALT_OPEN_ANYWAY_QUESTION = ("The question whether to open the installer, with the "
                            "buttons Move to Bin, Open Anyway and Done.")


# Not verified on macOS 26. Confirm in the real check.
CHOOSE_BY_HAND_STEPS = (
    "Click the Use menu and choose Select Software.",
    "Type part of {use_name} into the search field.",
    "Click {use_name} in the list, then click OK.",
    "Click Add.",
)

# Seen on macOS 26.5.2 in the real check, 30 November 2026.
REMOVE_PRINTER = (
    "Open the Apple menu, choose System Settings, then click Printers & Scanners. "
    "Click the printer, then click Remove Printer\u2026. Click Remove Printer to "
    "confirm.")
OPEN_FOLDER = ("Open the folder {folder} in Finder: choose Go > Go to Folder, "
               "type {folder} and press Return.")
TRASH = ("Choose File > Move to Trash. Finder asks for permission: use Touch ID, "
         "or click Use Password\u2026 and enter your password.")
COUNT_CHECK = "Finder's question names the number of items. It must say {count}."
FILTER_ICON = ("In icon view, this file has a blank icon with a question mark; "
               "the other filters have a black icon that says exec.")
REMOVAL_LEFT = ("An empty folder /Library/Printers/Resurrect/ and the installer's "
                "records stay on the Mac. They do not affect printing.")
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


def format_size(size: int) -> str:
    """Write a size in bytes as KB below 1048576, else as MB with one decimal,
    both rounded up."""
    if size < 1048576:
        return f"{math.ceil(size / 1024)} KB"
    return f"{math.ceil(size * 10 / 1048576) / 10:.1f} MB"

