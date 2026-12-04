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
HOME_LEAD = ("Often the printer itself is fine. The Mac is using a general driver "
             "that the printer does not understand. Type your model, and you get a "
             "driver made for it.")
SEARCH_LABEL = "Your printer model"
SEARCH_HELP = ("The model name is usually on the front of the printer, for example "
               "DCP-1610W.")
SEARCH_PLACEHOLDER = "For example 1610"
FIND_BUTTON = "Find my printer"
SEARCH_HINT = ("Find your printer's brand in the list further down and open it to "
               "see its models.")
SEARCH_NONE = "No model matches. Try only the number, for example 1610."
SEARCH_EMPTY = "Type the model name first, for example 1610."
RESULT_MANY = "{count} printers match. Choose yours:"
RESULT_TOO_MANY = ("{count} printers match. The first {limit} are shown. Type more "
                   "of the model name, or choose yours:")
RESULT_STEPS = "Steps for this model"
QUIET_FACTS = "Free \u00b7 No account \u00b7 macOS {macos} or later \u00b7 Printing only"
# Download counts from the GitHub releases (resurrect/site/downloads.py); shown
# only when the Generator runs with --downloads.
HOME_DOWNLOADS = "Downloads: {count}"
# The alt text of the live download-count image (--download-badges).
BADGE_ALT = "Number of downloads"
MODEL_DOWNLOADS = "Downloads: {count}"
SHEET_NOW = "Now"
SHEET_AFTER = "After"
OUTCOME_CAPTION = ("The same printer and the same page: first with the general "
                   "driver, then with a driver made for the printer.")
HOW_HEADING = "How it works"
HOW_STEPS = (
    ("Type your printer model", "Your printer appears under the field."),
    ("Download the installer", "One file. It goes to your Downloads folder."),
    ("Open the installer",
     "Some installers are signed by Apple and open straight away. Others are not "
     "signed yet, so the Mac first refuses to open them. The steps for your model "
     "say which, and show each click."),
    ("Add the printer and print",
     "In System Settings, choose the new driver for your printer. The steps for "
     "your model show where."),
)
MODELS_HEADING = "Every printer on the list"
GOOD_HEADING = "Good to know"
GOOD_PRINTED_NONE = ("Nobody has reported a print with these installers yet. Every "
                     "model here is on the list of its driver's authors.")
GOOD_PRINTED_ONE = (
    "So far one model has printed with these installers: the {model}, on macOS "
    "{major}. The other models are on their driver authors' lists, but nobody has "
    "reported a print for them yet.")
GOOD_PRINTED_MANY = (
    "So far {count} models have printed with these installers: {models}. The other "
    "models are on the driver authors' lists, but nobody has reported a print with "
    "these installers for them yet.")
GOOD_PRINTED_ITEM = "the {model}, on macOS {major}"
GOOD_MACS = ("The installers are built for Macs with Apple chips and for Intel Macs. "
             "So far only one of them has been installed, on one Mac.")
GOOD_ONLY_PRINTING = ("It adds printing only. It does not set up scanning, or "
                      "printing from an iPhone.")
MAKER_HEADING = "Who makes this"
MAKER_TEXT = (
    "I made this site after my own Brother printer printed blank pages on a new "
    "Mac. It is not a business. The drivers are written by their open-source "
    "authors; I only put them into an installer. All the code is public.")
DRIVER_CREDIT = "Driver: {name}, by {credit}."
CREDIT_FOLD = "Licence and source code"
BRAND_SUMMARY = "{manufacturer} ({count})"
EXCLUDED_SUMMARY = ("Models the drivers list but these installers do not serve "
                    "({count})")
MODEL_HEADING = "{model_name} on a Mac"
FOR_YOU_HEADING = "Is this for you?"
FOR_YOU = ("Yes, if you have a {model_name} and a Mac with macOS {macos} or later, and "
           "your pages come out blank or nothing prints.")
DOWNLOAD_BUTTON = "Download the installer"
DOWNLOAD_LINE = ("{file}, {size}. Free. Not signed yet, so step 1 takes a few "
                 "more clicks.")
WHY_BLOCKED = (
    "macOS opens an installer without asking only when it is signed with a "
    "certificate from Apple and checked by Apple. This installer is not signed yet. These "
    "steps tell macOS that you want to open it anyway.")
NOT_DONE_HEADING = "What this does not do"
NOT_DONE = ("This installer adds printing only. It does not make the printer "
            "visible to an iPhone, and it does not set up scanning on a model "
            "that can scan.")
# When the iPhone page is written (iphone-printing): the same facts, with
# the separate app named. {link} is the link to iphone.html.
NOT_DONE_IPHONE = ("This installer adds printing only. It does not by itself make "
                   "the printer visible to an iPhone: a separate app does that, "
                   "tried only with the Brother DCP-1610W ({link}). It does not set "
                   "up scanning on a model that can scan.")
IPHONE_LINK = "Print from an iPhone"
HOME_IPHONE_TEXT = ("A small app on your Mac can show the printer to your iPhone "
                    "while you keep the app open. I have tried it only with the "
                    "Brother DCP-1610W.")
REMOVAL_HEADING = "Remove the driver again"
REMOVAL_SUMMARY = "Show the {count} removal steps"
TECH_SUMMARY = "Technical details: driver, licence, checksums and installed files"
FILES_HEADING = "Files the installer places ({count})"
BY_HAND_SUMMARY = "If the Use field says something else"
TESTED_LABEL = "How far this model is tested:"
SOURCE_LINK = "Source code of this exact version"
MAKER_FIX_LABEL = "Maker and model name changed by me:"
HOME_BUILD_HEADING = "Build the installer yourself"
HOME_BUILD_TEXT = ("You can build the installer yourself on your own Mac: by hand, "
                   "or with my Kiro power.")
HOME_BUILD_LINK = "How to build it yourself"
MODEL_BUILD_LINK = "Build this installer yourself on your own Mac"
FAMILIAR_HEADING = "What other people report"
FAMILIAR_NOTE = ("The first two are reports found on forums; the last one is "
                 "mine. I cannot say whether this installer fixes each of them.")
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
BUILD_POWER = ("My Kiro power helps you write a recipe for another open-source "
               "driver and build its installer on your own Mac.")
POWER_LINK = "The power is in the repository: {link}"
# The power folder under the Repository_URL (Requirement 9.8).
POWER_PATH = "/tree/main/power"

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
    ("A new Mac, the printer added for the first time, blank pages and no "
     "error.",
     "my own Brother DCP-1610W", "October 2026", None),
)

# Sentences of the design's "Fixed texts".
PRINTED = "Printed on paper with macOS {major} on {date}."
NOT_REPORTED = ("Nobody has reported a print with this model yet. "
                "It is on the list of the driver's authors.")
# The minimum macOS version of the Package. The Data_File does not hold it; it is
# the 13.0 that the builder writes into the distribution file (tech.md).
MIN_MACOS = "13"
MACOS_SUPPORT = "This package supports macOS {macos} and later. Only macOS 26 was tested."
# For a driver with no shown Print_Report (Requirement 3.3).
MACOS_SUPPORT_UNINSTALLED = ("This package supports macOS {macos} and later. It was built "
                             "and checked on macOS 26, but nobody has installed it yet.")
REMOVAL_UNTRIED = ("Nobody has tried these removal steps yet. They will be checked "
                   "on a real Mac before I call them tested.")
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
# The <meta name="description"> of each page: the short text a search engine
# may show under the link.
HOME_DESCRIPTION = ("Does your printer print blank pages from your Mac? Type your "
                    "model and get a free installer with an open-source driver made "
                    "for it. No account, printing only.")
MODEL_DESCRIPTION = ("Does your {model_name} print blank pages from your Mac? A free "
                     "installer with an open-source driver made for it, and short "
                     "steps. No account, printing only.")
BUILD_DESCRIPTION = ("Build a macOS installer for an old printer from an open-source "
                     "driver, on your own Mac.")
IPHONE_DESCRIPTION = ("Print from your iPhone to an older printer your Mac already "
                      "prints to: a small free Mac app with one button.")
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

# For a notarized Package (package.notarized in the Data_File). Written from
# the windows the human saw on 2 December 2026, macOS 26.5.2, British
# English, after a download from a GitHub Release in Chrome: the Installer
# opened straight away, with no window about a file from the internet
# (installer lessons file). Only the first step differs from INSTALL_STEPS.
DOWNLOAD_LINE_NOTARIZED = ("{file}, {size}. Free. Signed with my Apple Developer ID "
                           "and checked by Apple.")
WHY_OPENS = ("This installer is signed with my Apple Developer ID and checked by "
             "Apple, so macOS opens it without asking you to allow it first.")
OPEN_STEP_NOTARIZED = ("Open the installer.", (
    "In your Downloads folder, double-click {file}. The installer opens.",
    "Click Continue. On the page Standard Install on \"Macintosh HD\", click "
    "Install.",
    "macOS says: Installer is trying to install new software. Use Touch ID, or "
    "click Use Password\u2026 and enter your Mac password.",
    "When it says The installation was successful, click Close. If macOS asks "
    "whether to move the installer to the Trash, either answer is fine.",
))
INSTALL_STEPS_NOTARIZED = (OPEN_STEP_NOTARIZED,) + INSTALL_STEPS[1:]


def notarized(package: dict) -> bool:
    """True only when the Data_File says the Package is notarized."""
    return package.get("notarized") is True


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

