"""The one script of the website: search.js, the model search on the home page.

SEARCH_SCRIPT is a fixed text, written to search.js byte for byte (design,
"Search script"). It is made once, when this module is imported, from
_TEMPLATE and five constants of texts.py, each written as a JavaScript
string with json.dumps. It is never built from a Data_File or Reports_File
value: the model names, links and tested lines reach it only through the
page, from each model's item in the brand Folds. It reads only the page;
it loads, stores and sends nothing.

One match, or a model chosen from the list, shows one Result_Card. Its
download button starts the download, then takes the same tab to the
Model_Page at its install steps. Several
matches show a plain list of model names to choose from, at most LIMIT,
with a count line. No match shows the search-none line. The button with an
empty field shows SEARCH_EMPTY. The brand Folds are not changed.
"""
from __future__ import annotations

import json

from resurrect.site import texts

LIMIT = 8
# After a click on the Result_Card download button, the same tab goes to
# <Model_Page>#STEPS_ANCHOR after STEPS_DELAY_MS (Requirement 2.18).
STEPS_ANCHOR = "install"
STEPS_DELAY_MS = 500

_TEMPLATE = """\
"use strict";
document.addEventListener("DOMContentLoaded", function () {
  var block = document.querySelector("div.search");
  var field = document.getElementById("q");
  var find = document.getElementById("find");
  var hint = document.querySelector("p.search-hint");
  var none = document.querySelector("p.search-none");
  var results = document.getElementById("results");
  var count = document.getElementById("result-count");
  var limit = @LIMIT@;
  var models = [];
  if (block === null || field === null || results === null || count === null) {
    return;
  }
  function normal(text) {
    return text.toLowerCase().replace(/[^a-z0-9]/g, "");
  }
  function fill(text, values) {
    return text.replace(/\\{(\\w+)\\}/g, function (all, name) {
      return String(values[name]);
    });
  }
  document.querySelectorAll("details.brand ul.model-list > li").forEach(function (item) {
    var link = item.querySelector("a.model-name");
    if (link === null) {
      return;
    }
    models.push({
      name: link.textContent,
      page: link.getAttribute("href"),
      download: item.getAttribute("data-download"),
      tested: item.getAttribute("data-tested"),
      key: normal(link.textContent)
    });
  });
  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text) {
      node.textContent = text;
    }
    return node;
  }
  function anchor(className, text, href) {
    var node = element("a", className, text);
    node.href = href;
    if (node.hostname !== window.location.hostname) {
      node.target = "_blank";
      node.rel = "noopener noreferrer";
    }
    return node;
  }
  function card(model) {
    var box = element("div", "result-card");
    var actions = element("p", "result-actions");
    var download = anchor("download", @DOWNLOAD@, model.download);
    if (download.hostname === window.location.hostname) {
      download.setAttribute("download", "");
    }
    download.addEventListener("click", function () {
      window.setTimeout(function () {
        window.location.assign(model.page + "#@ANCHOR@");
      }, @DELAY@);
    });
    actions.appendChild(download);
    actions.appendChild(document.createTextNode(" "));
    actions.appendChild(anchor("", @STEPS@, model.page));
    box.appendChild(element("p", "result-name", model.name));
    box.appendChild(element("p", "result-status", model.tested));
    box.appendChild(actions);
    return box;
  }
  function show() {
    var query = normal(field.value);
    var found;
    var exact;
    var list;
    while (results.firstChild) {
      results.removeChild(results.firstChild);
    }
    count.textContent = "";
    if (none !== null) {
      none.hidden = true;
    }
    if (query === "") {
      return;
    }
    found = models.filter(function (model) {
      return model.key.indexOf(query) !== -1;
    });
    exact = found.filter(function (model) {
      return model.key === query;
    });
    if (exact.length === 1) {
      found = exact;
    }
    if (found.length === 0) {
      if (none !== null) {
        none.hidden = false;
      }
      return;
    }
    if (found.length === 1) {
      results.appendChild(card(found[0]));
      return;
    }
    list = element("ul", "match-list");
    found.slice(0, limit).forEach(function (model) {
      var item = element("li", "");
      var pick = element("button", "match-pick", model.name);
      pick.type = "button";
      pick.addEventListener("click", function () {
        field.value = model.name;
        show();
      });
      item.appendChild(pick);
      list.appendChild(item);
    });
    results.appendChild(list);
    if (found.length > limit) {
      count.textContent = fill(@TOO_MANY@, {count: found.length, limit: limit});
    } else {
      count.textContent = fill(@MANY@, {count: found.length});
    }
  }
  block.hidden = false;
  if (hint !== null) {
    hint.hidden = true;
  }
  field.addEventListener("input", show);
  if (find !== null) {
    find.addEventListener("click", function () {
      show();
      if (normal(field.value) === "") {
        count.textContent = @EMPTY@;
      }
      field.focus();
    });
  }
  show();
});
"""


def _script() -> str:
    values = {
        "@LIMIT@": str(LIMIT),
        "@ANCHOR@": STEPS_ANCHOR,
        "@DELAY@": str(STEPS_DELAY_MS),
        "@DOWNLOAD@": json.dumps(texts.DOWNLOAD_BUTTON),
        "@STEPS@": json.dumps(texts.RESULT_STEPS),
        "@MANY@": json.dumps(texts.RESULT_MANY),
        "@TOO_MANY@": json.dumps(texts.RESULT_TOO_MANY),
        "@EMPTY@": json.dumps(texts.SEARCH_EMPTY),
    }
    text = _TEMPLATE
    for marker, value in values.items():
        text = text.replace(marker, value)
    return text


SEARCH_SCRIPT = _script()
