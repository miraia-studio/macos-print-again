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
