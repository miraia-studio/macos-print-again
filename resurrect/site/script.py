"""The one script of the website: search.js, the model search on the home page.

SEARCH_SCRIPT is a fixed text. It is written to search.js byte for byte and
is never built from a Data_File or Reports_File value. It reads only the
page; it loads, stores and sends nothing (design, "Search script").

With a query, it opens each brand Fold with a match, hides the models that
do not match and hides each brand Fold without a match. It remembers, in a
plain array, the brand Folds it opened. With an empty query, it shows every
model and brand again and closes only the Folds it opened; Folds the
visitor opened by hand stay open.
"""
from __future__ import annotations

SEARCH_SCRIPT = """\
"use strict";
document.addEventListener("DOMContentLoaded", function () {
  var block = document.querySelector("div.search");
  var field = document.getElementById("q");
  var hint = document.querySelector("p.search-hint");
  var none = document.querySelector("p.search-none");
  var opened = [];
  if (block === null || field === null) {
    return;
  }
  function normal(text) {
    return text.toLowerCase().replace(/[^a-z0-9]/g, "");
  }
  function brands() {
    return document.querySelectorAll("details.brand");
  }
  function items(brand) {
    return brand.querySelectorAll("ul.model-list > li");
  }
  function restore() {
    brands().forEach(function (brand) {
      brand.hidden = false;
      items(brand).forEach(function (item) {
        item.hidden = false;
      });
    });
    opened.forEach(function (brand) {
      brand.open = false;
    });
    opened = [];
    if (none !== null) {
      none.hidden = true;
    }
  }
  function filter() {
    var query = normal(field.value);
    var found = 0;
    if (query === "") {
      restore();
      return;
    }
    brands().forEach(function (brand) {
      var shown = 0;
      items(brand).forEach(function (item) {
        var link = item.querySelector("a.model-name");
        var match = link !== null && normal(link.textContent).indexOf(query) !== -1;
        item.hidden = !match;
        shown += match ? 1 : 0;
      });
      brand.hidden = shown === 0;
      if (shown > 0 && !brand.open) {
        brand.open = true;
        if (opened.indexOf(brand) === -1) {
          opened.push(brand);
        }
      }
      found += shown;
    });
    if (none !== null) {
      none.hidden = found > 0;
    }
  }
  block.hidden = false;
  if (hint !== null) {
    hint.hidden = true;
  }
  field.addEventListener("input", filter);
  filter();
});
"""
